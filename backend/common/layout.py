"""Raster document layout analysis: text, framed tables, figures and panels.

Detection runs on an enhanced copy of the page (flat-field illumination
correction and unsharp masking, with upscaling for small images). Exported
pixels always come from the untouched original; enhancement only improves
recognition.

The resulting mask marks content that must stay above the watermark:
glyph and table-line pixels, coloured fills, whole figure rectangles and
whole colour panels (cards, callouts and caption bands, together with the
text and figures inside them). Paper, the gaps between letters and blank
table-cell interiors remain eligible for the watermark, matching the native
PDF under-content layer, where filled shapes also cover the watermark.
"""
from collections import Counter
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image

from common.pdf import UnsupportedDocument

WORK_SIDE = 1600      # Longest side of the classification copy.
MAX_REGIONS = 400     # Bound the region list returned to the browser.
INK_DELTA = 40        # Sharpened luminance this far below paper is ink.
COLOUR_DELTA = 24     # Channel difference from paper that counts as content.
PANEL_DELTA = 3       # A flat, sharply bounded fill this far from paper is a panel.
PANEL_SIDE = 800      # Longest side of the panel-detection copy.
MAX_PANELS = 24


@dataclass
class Layout:
    mask: np.ndarray                      # uint8, 255 marks protected content
    regions: list = field(default_factory=list)
    alpha: np.ndarray = None              # uint8 soft foreground alpha (matted edges)
    colour: np.ndarray = None             # uint8 RGB foreground, edge colours decontaminated
    backing: np.ndarray = None            # uint8 RGB local paper colour, painted under the watermark
    paper: str = None                     # '#rrggbb' typical backing colour, for the browser preview

    def summary(self):
        counts = Counter(region['kind'] for region in self.regions)
        return {kind: counts[kind] for kind in ('text', 'table', 'figure', 'panel')}

    def as_dict(self):
        layout = {'version': 1, 'counts': self.summary(), 'regions': self.regions[:MAX_REGIONS]}
        if self.paper:
            layout['paper'] = self.paper
        return layout


def rgb_array(image):
    flattened = Image.new('RGBA', image.size, 'white')
    flattened.alpha_composite(image.convert('RGBA'))
    return np.asarray(flattened.convert('RGB'))


def paper_color(rgb):
    """Estimate the dominant paper colour from bands just inside the margin."""
    h, w = rgb.shape[:2]
    factor = min(1, 500 / max(h, w))
    small = cv2.resize(rgb, (max(1, round(w * factor)), max(1, round(h * factor))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    samples = []
    # Sample inside the margin too: scans often have a thin frame unrelated to the paper.
    for fraction in (.02, .04, .06):
        inset = max(1, round(min(sh, sw) * fraction))
        top, bottom = min(inset, sh - 1), max(0, sh - 1 - inset)
        left, right = min(inset, sw - 1), max(0, sw - 1 - inset)
        samples += [small[top, left:right + 1], small[bottom, left:right + 1],
                    small[top:bottom + 1, left], small[top:bottom + 1, right]]
    pixels = np.concatenate(samples) if samples else small.reshape(-1, 3)
    buckets = Counter(map(tuple, pixels // 16))
    bucket, count = buckets.most_common(1)[0]
    if count < len(pixels) * .5:
        raise UnsupportedDocument('A plain image background could not be separated reliably. '
                                  'Use a document image with a uniform background.')
    chosen = pixels[np.all(pixels // 16 == np.array(bucket), axis=1)]
    return chosen.mean(axis=0)


def paper_illumination(gray, tiles=24):
    """Fit a smooth quadratic paper-brightness surface, ignoring figures.

    Each tile contributes its 90th-percentile brightness (paper, not ink).
    Tiles darker than the fit, such as those inside photos, are rejected
    iteratively, so large figures do not distort the estimate.
    """
    h, w = gray.shape
    factor = min(1, 800 / max(h, w))
    small = cv2.resize(gray, (max(1, round(w * factor)), max(1, round(h * factor))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape
    ys, xs = np.linspace(0, sh, min(tiles, sh) + 1).astype(int), np.linspace(0, sw, min(tiles, sw) + 1).astype(int)
    samples = [(np.percentile(small[y0:y1, x0:x1], 90), (x0 + x1) / 2 / sw, (y0 + y1) / 2 / sh)
               for y0, y1 in zip(ys, ys[1:]) for x0, x1 in zip(xs, xs[1:]) if y1 > y0 and x1 > x0]
    values = np.array([s[0] for s in samples])
    x, y = np.array([s[1] for s in samples]), np.array([s[2] for s in samples])
    terms = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=1)
    keep = np.ones(len(values), bool)
    for _ in range(5):
        coefficients = np.linalg.lstsq(terms[keep], values[keep], rcond=None)[0]
        fitted = terms @ coefficients
        updated = values >= fitted - 10
        if updated.sum() < 6 or (updated == keep).all():
            break
        keep = updated
    gy, gx = np.mgrid[0:64, 0:64] / 63
    grid = np.stack([np.ones_like(gx), gx, gy, gx * gx, gx * gy, gy * gy], axis=2) @ coefficients
    surface = cv2.resize(grid.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(surface, 32, 255)


def flatten(rgb):
    """Remove scan shading so the paper has one colour; ink keeps its contrast.

    Returns the corrected copy and the per-pixel gain (None when the
    lighting is already even).
    """
    surface = paper_illumination(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))
    gain = (float(surface.max()) / surface).astype(np.float32)
    if gain.max() < 1.02:
        return rgb, None
    return np.clip(rgb.astype(np.float32) * gain[..., None], 0, 255).astype(np.uint8), gain


def sharpen(gray):
    """Unsharp masking so thin, blurred or compressed strokes cross the threshold."""
    blurred = cv2.GaussianBlur(gray, (0, 0), 1.0)
    return cv2.addWeighted(gray, 1.6, blurred, -.6, 0)


def drop_specks(binary, max_area):
    """Remove isolated compression noise while keeping dots and punctuation."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if count <= 1:
        return binary
    speck = stats[:, cv2.CC_STAT_AREA] <= max_area
    speck[0] = False
    binary = binary.copy()
    binary[speck[labels]] = 0
    return binary


def drop_isolated_specks(binary):
    """Remove scan dirt: tiny marks with no other content nearby.

    Punctuation, i-dots and diacritics sit next to their letters, and the
    dots of a dotted leader line ("........") or of stippling sit next to each
    other, so only a mark that is truly alone goes: no larger content and
    fewer than two other small marks within reach. The watermark then covers it.
    """
    h, w = binary.shape
    short = min(h, w)
    max_area, radius = max(6, round((short / 300) ** 2 * 4)), max(6, round(short / 60))
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if count <= 1:
        return binary
    small = stats[:, cv2.CC_STAT_AREA] <= max_area
    small[0] = False
    larger = (binary > 0) & ~small[labels]
    reach = cv2.dilate(larger.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1,) * 2)) > 0
    keep = np.zeros(count, bool)
    keep[np.unique(labels[reach & (labels > 0)])] = True   # Small marks near larger content.
    # Small marks in a group (dotted lines, stippling): count the other marks
    # whose centres lie within twice that reach, so the end dot of a leader
    # line still sees its neighbours on one side.
    centres = np.zeros((h, w), np.float32)
    xs = np.clip(centroids[1:, 0].round().astype(int), 0, w - 1)
    ys = np.clip(centroids[1:, 1].round().astype(int), 0, h - 1)
    np.add.at(centres, (ys[small[1:]], xs[small[1:]]), 1)
    nearby = cv2.boxFilter(centres, -1, (4 * radius + 1,) * 2, normalize=False, borderType=cv2.BORDER_CONSTANT)
    grouped = np.zeros(count, bool)
    grouped[1:] = nearby[ys, xs] - 1 >= 2
    dirt = small & ~keep & ~grouped
    if not dirt.any():
        return binary
    binary = binary.copy()
    binary[dirt[labels]] = 0
    return binary


def line_art(rgb, paper, box):
    """True when a figure is ink drawn on paper (maps, diagrams, line drawings).

    Its light areas are paper, so it is protected stroke by stroke like text;
    photographs, mostly continuous tone, are protected as whole rectangles.
    """
    x0, y0, x1, y1 = box
    region = rgb[y0:y1, x0:x1].astype(np.int16)
    if not region.size:
        return False
    paper_like = (np.abs(region - paper.astype(np.int16)).max(axis=2) < 30).mean()
    luminance = region @ np.array([.299, .587, .114])
    dark = (luminance < float(paper @ np.array([.299, .587, .114])) - 120).mean()
    if paper_like < .5:
        return False
    if 1 - paper_like - dark <= .2:
        return True
    # Blurry bold print and coloured stamps have many mid-tones, but every one
    # lies on a thin stroke right beside paper. A photograph's tones fill
    # broad areas far from any paper.
    reach = max(4, round(min(rgb.shape[:2]) / 300))
    strokes = (np.abs(region - paper.astype(np.int16)).max(axis=2) >= 30).astype(np.uint8)
    inner = cv2.distanceTransform(strokes, cv2.DIST_L2, 3) > reach
    return inner.mean() <= .06


def content_pixels(rgb):
    """Enhance a detection copy and mark every non-paper pixel.

    Returns the binary content mask, the illumination-corrected copy, the
    paper colour estimated from it and the illumination gain (or None).
    """
    rgb, gain = flatten(rgb)
    paper = paper_color(rgb)
    paper_level = float(cv2.cvtColor(paper.astype(np.uint8)[None, None], cv2.COLOR_RGB2GRAY)[0, 0])
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    ink = sharpen(gray) < paper_level - INK_DELTA
    colour = np.abs(rgb.astype(np.int16) - paper.astype(np.int16)).max(axis=2) > COLOUR_DELTA
    # JPEG chroma blotches and sub-pixel (ClearType) fringes beside dark text
    # are pale and weakly saturated; they are not content. Saturated or darker
    # colours, and colour away from ink, still are.
    chroma = (rgb.max(axis=2).astype(np.int16) - rgb.min(axis=2)) - int(paper.max() - paper.min())
    beside_ink = cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    fringe = colour & ~ink & beside_ink & (np.abs(paper_level - gray.astype(np.float32)) < 30) & (chroma < 60)
    binary = ((ink | (colour & ~fringe)) * 255).astype(np.uint8)
    binary = drop_isolated_specks(binary)
    return drop_specks(binary, 2 if max(rgb.shape[:2]) < 1500 else 4), rgb, paper, gain


def find_panels(rgb, paper):
    """Find colour-filled boxes: slide cards, callouts and caption bands.

    Such fills can differ from the paper by only a few levels, well below the
    content threshold, so they are recognised by shape instead: a large,
    uniformly coloured, nearly rectangular area with a sharp boundary.
    Smooth shading left over from scanning has no sharp boundary, and JPEG
    noise is neither uniform over a large area nor rectangular.

    Returns (x0, y0, x1, y1, filled mask) tuples in the coordinates of
    ``rgb``; the mask covers the panel including everything inside it.
    """
    h, w = rgb.shape[:2]
    factor = min(1, PANEL_SIDE / max(h, w))
    small = rgb if factor == 1 else cv2.resize(rgb, (max(1, round(w * factor)), max(1, round(h * factor))), interpolation=cv2.INTER_AREA)
    small = cv2.medianBlur(np.ascontiguousarray(small), 5)
    sh, sw = small.shape[:2]
    signed = small.astype(np.int16)
    tint = np.abs(signed - paper.astype(np.int16)).max(axis=2)

    def gradient(size):
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (size, size))
        return (cv2.dilate(small, kernel).astype(np.int16) - cv2.erode(small, kernel)).max(axis=2)
    flat, step = gradient(3) <= 2, gradient(5)
    fill = (tint >= PANEL_DELTA) & flat
    paper_like = (tint < PANEL_DELTA) & flat
    seed_count, seed_labels, seed_stats, _ = cv2.connectedComponentsWithStats(fill.astype(np.uint8), connectivity=4)
    shortest = min(sh, sw)
    panels, covered = [], np.zeros((sh, sw), bool)
    for seed in np.argsort(-seed_stats[:, cv2.CC_STAT_AREA])[:40]:
        if seed == 0 or seed_stats[seed, cv2.CC_STAT_AREA] < sh * sw * .002:
            continue
        sx, sy = np.argwhere(seed_labels == seed)[0][::-1]
        if covered[sy, sx]:
            continue  # Already part of an accepted panel.
        colour = np.median(signed[seed_labels == seed], axis=0)
        # Every flat pixel of this colour; text inside a band can leave only
        # slivers of it, so bridge gaps across non-paper pixels (glyphs, their
        # edges, picture texture) but never across plain paper or other fills.
        same = fill & (np.abs(signed - colour).max(axis=2) <= 4)
        bridged = cv2.morphologyEx(same.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8)).astype(bool)
        grown_region = (same | (bridged & ~paper_like & ~fill)).astype(np.uint8)
        _, region_labels, region_stats, _ = cv2.connectedComponentsWithStats(grown_region, connectivity=4)
        label = region_labels[sy, sx]
        x, y, bw, bh, _ = (int(v) for v in region_stats[label])
        own = region_labels[y:y + bh, x:x + bw] == label
        area = int((own & same[y:y + bh, x:x + bw]).sum())   # The fill itself, not bridged pixels.
        if area < sh * sw * .01:
            continue
        if bw < shortest * .03 or bh < shortest * .03 or bw * bh >= sh * sw * .9:
            continue  # Thin rules are not panels; a page-sized fill is a second paper tone.
        contours, _ = cv2.findContours(own.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros((bh, bw), np.uint8)
        cv2.drawContours(filled, contours, -1, 1, thickness=cv2.FILLED)
        # Text can cut a band's fill open along one side; non-paper pixels
        # inside the convex outline belong to it. Plain paper never does, so an
        # L-shaped fill beside paper still fails the box test below.
        hull = np.zeros_like(filled)
        cv2.fillConvexPoly(hull, cv2.convexHull(cv2.findNonZero(filled)), 1)
        filled = filled | (hull & ~paper_like[y:y + bh, x:x + bw])
        # A closed ring (the border of a framed picture or card) also qualifies:
        # the whole framed box, with what it holds, is one unit.
        if filled.sum() < bw * bh * .85:
            continue  # Not box-shaped.
        eroded = cv2.erode(filled, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0)
        ys, xs = np.nonzero(filled > eroded)
        ys, xs = ys + y, xs + x
        inner = (xs > 1) & (xs < sw - 2) & (ys > 1) & (ys < sh - 2)  # Page edges have no visible boundary.
        if inner.any() and (step[ys[inner], xs[inner]] >= 2).mean() < .6:
            continue  # Smooth shading fades into the paper without an edge.
        # Grow outward across non-paper pixels only: this takes in a thin frame
        # around a picture or card (too small to be a panel on its own) and the
        # anti-aliased edge of the fill, and stops at plain paper.
        reach, pad = 8, 1
        wx0, wy0, wx1, wy1 = max(0, x - reach), max(0, y - reach), min(sw, x + bw + reach), min(sh, y + bh + reach)
        region = np.zeros((wy1 - wy0, wx1 - wx0), np.uint8)
        region[y - wy0:y - wy0 + bh, x - wx0:x - wx0 + bw] = filled
        passable = ~paper_like[wy0:wy1, wx0:wx1]
        for _ in range(reach):
            region = region | (cv2.dilate(region, np.ones((3, 3), np.uint8)) & passable)
        # Content touching the frame (a picture drawn to its edge) blocks that
        # growth; a panel is box-shaped, so take every non-paper pixel inside
        # its convex outline as well.
        hull = np.zeros_like(region)
        cv2.fillConvexPoly(hull, cv2.convexHull(cv2.findNonZero(region)), 1)
        region = region | (hull & passable)
        ys_, xs_ = np.nonzero(region)
        x, y = wx0 + int(xs_.min()), wy0 + int(ys_.min())
        bw, bh = wx0 + int(xs_.max()) + 1 - x, wy0 + int(ys_.max()) + 1 - y
        filled = region[y - wy0:y - wy0 + bh, x - wx0:x - wx0 + bw]
        # Finally cover the last anti-aliased pixels so no watermark seam shows.
        sx0, sy0, sx1, sy1 = max(0, x - pad), max(0, y - pad), min(sw, x + bw + pad), min(sh, y + bh + pad)
        grown = np.zeros((sy1 - sy0, sx1 - sx0), np.uint8)
        grown[y - sy0:y - sy0 + bh, x - sx0:x - sx0 + bw] = filled
        grown = cv2.dilate(grown, np.ones((2 * pad + 1, 2 * pad + 1), np.uint8))
        x0, y0 = int(sx0 / factor), int(sy0 / factor)
        x1, y1 = min(w, int(np.ceil(sx1 / factor))), min(h, int(np.ceil(sy1 / factor)))
        mask = cv2.resize(grown * 255, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
        covered[sy0:sy1, sx0:sx1] |= grown.astype(bool)
        panels.append((x0, y0, x1, y1, mask))
        if len(panels) == MAX_PANELS:
            break
    return panels


def work_copy(binary):
    """Downscale large pages; upscale small ones so thin strokes stay connected."""
    h, w = binary.shape
    scale = WORK_SIDE / max(h, w)
    scale = min(scale, 2) if scale > 1 else scale
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    method = cv2.INTER_AREA if scale < 1 else cv2.INTER_NEAREST
    return (cv2.resize(binary, size, interpolation=method) > 0).astype(np.uint8) * 255, scale


def line_components(binary, kernel, horizontal, thickness):
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, kernel))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(opened, connectivity=8)
    # Solid fills also survive opening; genuine rules are thin.
    thin = stats[:, cv2.CC_STAT_HEIGHT if horizontal else cv2.CC_STAT_WIDTH] <= thickness
    thin[0] = False
    kept = [tuple(int(v) for v in stats[label][:4]) for label in range(1, count) if thin[label]]
    return (thin[labels] * 255).astype(np.uint8), kept


def find_tables(binary):
    h, w = binary.shape
    thickness = max(4, round(min(h, w) / 120))
    # Solid fills (shaded header rows, photos) would merge with the rules they touch.
    solid = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (thickness + 1, thickness + 1)))
    strokes = binary & ~solid
    horizontal, rows = line_components(strokes, (max(20, w // 30), 1), True, thickness)
    vertical, columns = line_components(strokes, (1, max(20, h // 30)), False, thickness)
    grow = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    joints = cv2.dilate(horizontal, grow) & cv2.dilate(vertical, grow)
    joint_count, _, joint_stats, joint_centers = cv2.connectedComponentsWithStats(joints, connectivity=8)
    grid = cv2.dilate(horizontal | vertical, grow)
    # Shaded cells belong to the ruled grid they touch.
    fill_count, fills = cv2.connectedComponents(solid, connectivity=8)
    touching = np.unique(fills[(grid > 0) & (fills > 0)])
    if len(touching):
        grid = grid | (np.isin(fills, touching) * 255).astype(np.uint8)
    grid_count, grid_labels, grid_stats, _ = cv2.connectedComponentsWithStats(grid, connectivity=8)
    # Count only rules and joints connected to each grid, so a page frame
    # enclosing a separate table is not mistaken for a table itself.
    owner = lambda x, y: grid_labels[min(h - 1, int(y)), min(w - 1, int(x))]
    tables = []
    for label in range(1, grid_count):
        x, y, cw, ch, _ = grid_stats[label]
        if cw < w * .06 or ch < h * .03:
            continue
        nh = sum(1 for rx, ry, rw, rh in rows if rw >= cw * .3 and owner(rx + rw / 2, ry + rh / 2) == label)
        nv = sum(1 for cx, cy, cw_, ch_ in columns if ch_ >= ch * .3 and owner(cx + cw_ / 2, cy + ch_ / 2) == label)
        nj = sum(1 for jx, jy in joint_centers[1:joint_count] if owner(jx, jy) == label)
        # A page border or framed photo has four joints; a table has inner rules.
        if nh >= 2 and nv >= 2 and max(nh, nv) >= 3 and nj >= 6:
            tables.append((int(x), int(y), int(cw), int(ch)))
    return tables, horizontal | vertical


def runs(active):
    """Contiguous (start, end) index ranges where a 1-D mask is true."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], active.astype(np.int8), [0]))))
    return list(zip(edges[::2], edges[1::2]))


def line_structured(region, th):
    """True when rows alternate between text lines and gaps, unlike photos."""
    profile = region.mean(axis=1)
    if not profile.max():
        return False
    spans = [(a, b) for a, b in runs(profile > profile.max() * .25) if th * .4 <= b - a <= th * 3]
    return len(spans) >= 3 and sum(b - a for a, b in spans) >= len(profile) * .3


def text_lines(text, th, tallest):
    """Group glyphs into blocks, then split blocks into lines by row profile."""
    blocks = cv2.dilate(text, cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, round(th * 1.2)) | 1, max(1, round(th * .5)) | 1)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(blocks, connectivity=8)
    lines = []
    for label in range(1, count):
        x, y, bw, bh, _ = stats[label]
        if bh < max(3, th * .6) or bw < th * .8:
            continue
        region = (text[y:y + bh, x:x + bw] > 0) & (labels[y:y + bh, x:x + bw] == label)
        profile = region.sum(axis=1)
        spans = runs(profile > max(1, profile.max() * .12))
        merged = []
        for start, end in spans:
            # Re-attach i-dots, accents and descenders separated by a tiny gap.
            if merged and start - merged[-1][1] <= max(1, th * .3) and min(end - start, merged[-1][1] - merged[-1][0]) < th * .6:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        for start, end in merged:
            if not max(3, th * .5) <= end - start <= tallest:
                continue
            columns = np.flatnonzero(region[start:end].any(axis=0))
            if len(columns) and region[start:end, columns[0]:columns[-1] + 1].mean() >= .85:
                continue  # A solid bar or stripe is decoration, not a line of text.
            if len(columns) and columns[-1] - columns[0] + 1 >= th * .8:
                lines.append((int(x + columns[0]), int(y + start), int(columns[-1] - columns[0] + 1), int(end - start)))
    return lines


def text_height(stats, page_height):
    heights = [h for _, _, w, h, area in stats[1:] if 3 <= h <= page_height / 10 and w <= h * 3]
    return float(np.median(heights)) if heights else 12.0


def classify(binary):
    """Return (tables, figures, text lines) as work-copy rectangles."""
    h, w = binary.shape
    tables, rules = find_tables(binary)
    # Remove only table rules: tall letters such as I or l and the edges of
    # framed boxes are not table structure.
    table_area = np.zeros_like(binary)
    for x, y, cw, ch in tables:
        table_area[max(0, y - 3):y + ch + 3, max(0, x - 3):x + cw + 3] = 255
    content = binary & ~(cv2.dilate(rules, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))) & table_area)
    raw_count, raw_labels, raw_stats, _ = cv2.connectedComponentsWithStats(content, connectivity=8)
    th = text_height(raw_stats, h)
    # Mostly horizontal growth joins letters into words without merging paragraph lines.
    grown = cv2.dilate(content, cv2.getStructuringElement(cv2.MORPH_RECT, (max(3, round(th * .5)) | 1, 3)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(grown, connectivity=8)
    in_table = lambda x, y, bw, bh: any(tx <= x + bw / 2 <= tx + tw and ty <= y + bh / 2 <= ty + th_ for tx, ty, tw, th_ in tables)
    figures = []
    for label in range(1, count):
        x, y, cw, ch, _ = stats[label]
        if ch < th * 3.5 or cw < th * 3.5 or cw * ch < w * h * .004 or in_table(x, y, cw, ch):
            continue
        members = np.unique(raw_labels[y:y + ch, x:x + cw][labels[y:y + ch, x:x + cw] == label])
        members = members[members > 0]
        if not len(members):
            continue
        member_stats = raw_stats[members]
        area = member_stats[:, cv2.CC_STAT_AREA].sum()
        if cw * ch > w * h * .85 and area < cw * ch * .05:
            continue  # A thin page frame is protected pixel by pixel, not as a box.
        mh, mw = member_stats[:, cv2.CC_STAT_HEIGHT], member_stats[:, cv2.CC_STAT_WIDTH]
        glyph = ((mh <= th * 2.5) & (mw <= th * 4)) | ((ch <= th * 8) & (mh >= ch * .45) & (mw <= mh * 1.3))
        if member_stats[glyph, cv2.CC_STAT_AREA].sum() >= area * .6:
            continue  # Large headings and dense paragraphs are text, not figures.
        region = (content[y:y + ch, x:x + cw] > 0) & (labels[y:y + ch, x:x + cw] == label)
        if region.mean() < .55 and line_structured(region, th):
            continue  # Touching text lines still show a periodic row profile.
        figures.append((x, y, cw, ch))
    covered = np.zeros_like(content)
    for x, y, cw, ch in figures:
        covered[y:y + ch, x:x + cw] = 255
    tallest = max(th * 3, h * .12)  # Headings are text too.
    # Shaded table rows are reported as part of their table, not as text.
    lines = [box for box in text_lines(content & ~covered, th, tallest) if not (in_table(*box) and box[3] > th * 2)]
    lines.sort(key=lambda box: (box[1], box[0]))
    return tables, figures, lines


STAMP_CHROMA = 50     # Saturation above the paper's that marks coloured ink.


def coloured_ink(rgb, binary, paper, away_from_dark=False):
    """Strokes of genuinely coloured ink (stamps, coloured pen or print).

    The ink must be clearly coloured and reasonably light (red, blue, violet):
    very dark ink such as navy text has some channel spread but no real hue.
    Thin remains such as sub-pixel colour fringes are opened away. Fringes
    also hug dark text, so ``away_from_dark`` additionally discards coloured
    pixels right beside dark ink; a stamp crossing black text loses only its
    crossing points. Returns a uint8 0/1 mask.
    """
    brightest = rgb.max(axis=2).astype(np.int16)
    spread = brightest - rgb.min(axis=2)
    chroma = spread - int(paper.max() - paper.min())
    hued = (chroma >= STAMP_CHROMA) & (brightest >= 100) & (spread >= brightest * .4)
    coloured = hued & (binary > 0)
    if away_from_dark:
        dark = (rgb @ np.array([.299, .587, .114]) < 90) & ~hued & (binary > 0)
        coloured &= ~(cv2.dilate(dark.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    coloured = coloured.astype(np.uint8)
    return cv2.morphologyEx(coloured, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))


def find_stamps(coloured):
    """Find coloured stamps and seals: compact clusters of coloured ink.

    A seal reads as one object, so the watermark should not run through the
    paper between its rings, star and lettering. Long coloured text lines are
    rejected by their elongation, scattered marks by their low ink density.

    Returns (x0, y0, x1, y1, convex hull points) tuples in image coordinates.
    """
    h, w = coloured.shape
    if not coloured.any():
        return []
    factor = min(1, 1000 / max(h, w))
    small = cv2.resize(coloured * 255, (max(1, round(w * factor)), max(1, round(h * factor))),
                       interpolation=cv2.INTER_AREA) > 0
    sh, sw = small.shape
    short = min(sh, sw)
    size = max(3, round(short * .02)) | 1
    closed = cv2.morphologyEx(small.astype(np.uint8), cv2.MORPH_CLOSE,
                              cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    stamps = []
    for label in range(1, count):
        x, y, bw, bh, _ = (int(v) for v in stats[label])
        if min(bw, bh) < short * .04 or max(bw, bh) > 3 * min(bw, bh):
            continue  # Too small, or an elongated line of coloured text.
        hull = cv2.convexHull(cv2.findNonZero((labels == label).astype(np.uint8)))
        hull_area = cv2.contourArea(hull)
        if not sh * sw * .002 <= hull_area <= sh * sw * .15:
            continue
        inside = np.zeros((sh, sw), np.uint8)
        cv2.fillConvexPoly(inside, hull, 1)
        if (small & (inside > 0)).sum() < hull_area * .08:
            continue  # Scattered coloured marks, not one stamp.
        points = np.round(hull.reshape(-1, 2) / factor).astype(np.int32)
        points[:, 0] = points[:, 0].clip(0, w - 1)
        points[:, 1] = points[:, 1].clip(0, h - 1)
        x0, y0 = points.min(axis=0)
        x1, y1 = points.max(axis=0) + 1
        stamps.append((int(x0), int(y0), int(x1), int(y1), points))
    return stamps


def matte(rgb, paper, gain, binary, mask, hard, colour_zone=None, strip=64):
    """Soft, decontaminated edges for the protected foreground.

    An anti-aliased edge pixel is a mix C = a*F + (1 - a)*P of the content
    colour F and the local paper colour P. Keeping such pixels opaque leaves a
    pale ring of paper around every letter on top of the watermark. Instead,
    F is estimated from the strongest ink pixels nearby and a is solved from
    the pixel's luminance, so the composite keeps the original brightness of
    every edge. Letter edges are stored in that clean ink colour: JPEG colour
    noise and sub-pixel colour fringes are dropped, and specks too faint to
    be ink become transparent, so the watermark covers them. Only pixels next
    to recognised ink are considered.

    ``binary`` marks content pixels, ``mask`` protected pixels (content widened
    to cover anti-aliasing), ``colour_zone`` the surroundings of coloured ink
    strokes (stamps), and ``hard`` whole figures and panels,
    whose interiors stay opaque and whose rims are matted against their own
    interior colour. Processed in row strips to bound memory.

    Returns uint8 (alpha, colour, backing). ``backing`` is the local paper
    colour; export paints it under the watermark wherever alpha > 0, so the
    original ink beneath a soft edge is not counted twice.
    """
    h, w = mask.shape
    alpha, colour, backing = np.zeros((h, w), np.uint8), rgb.copy(), np.empty_like(rgb)
    # Within one pixel of recognised ink (the protected mask); farther pixels
    # are paper or compression noise and stay under the watermark.
    glyph_zone = (mask & ~hard) > 0
    ink_pixels = (binary & ~hard) > 0
    # Ink pixels surrounded by ink are solid, not edge mixes. Use the raw
    # content pixels: the widened mask would close small gaps such as the one
    # between the dot and the stem of an "i".
    glyph_core = cv2.erode(binary & ~hard, np.ones((3, 3), np.uint8)) > 0
    core = cv2.erode(hard, np.ones((7, 7), np.uint8)) > 0
    pad = 6
    for top in range(0, h, strip):
        y0, y1 = max(0, top - pad), min(h, top + strip + pad)
        C = rgb[y0:y1].astype(np.float32)
        P = np.broadcast_to(paper.astype(np.float32), C.shape) if gain is None else paper.astype(np.float32) / gain[y0:y1, :, None]
        diff = C - P
        d = np.sqrt((diff * diff).sum(axis=2))

        def estimate(weight, size):
            total = cv2.blur(weight, (size, size))
            mean = np.stack([cv2.blur(weight * C[..., c], (size, size)) for c in range(3)], axis=2)
            return mean / np.maximum(total, 1e-12)[..., None], total > 1e-9
        # Glyphs and rules: the strongest recognised ink pixels nearby give the
        # ink colour (never noise, which is not recognised as ink).
        zone = glyph_zone[y0:y1]
        ink, ink_known = estimate(np.where(ink_pixels[y0:y1], (d / 64) ** 6, 0).astype(np.float32), 5)
        F = ink - P
        D = np.sqrt((F * F).sum(axis=2))
        luma = np.array([.299, .587, .114], np.float32)
        paper_l, pixel_l, ink_l = P @ luma, C @ luma, ink @ luma
        by_luma = np.clip((paper_l - pixel_l) / np.maximum(paper_l - ink_l, 1e-6), 0, 1)
        by_colour = np.clip((diff * F).sum(axis=2) / np.maximum(D * D, 1e-6), 0, 1)
        # Luminance carries the shape of an edge without JPEG chroma noise; ink
        # close to the paper's brightness (e.g. yellow) needs the colour vector.
        a = np.where(paper_l - ink_l >= 30, by_luma, by_colour)
        a = np.where(D < 40, 0, a)  # 'Ink' this close to paper is compression noise, not content.
        # Ink about as bright as the paper must be clearly coloured (yellow
        # print). Photo glare (lighter than the paper) and pale colour halos
        # are not; on top of the watermark they would read as white specks.
        ink_top, ink_spread = ink.max(axis=2), ink.max(axis=2) - ink.min(axis=2)
        a = np.where((paper_l - ink_l < 30) & (ink_spread < ink_top * .4), 0, a)
        # Coloured ink (a red stamp, blue pen, coloured text) is pressed onto
        # the page, so its faded parts are thin ink, not paper. Measure their
        # coverage along the full colour vector from paper to ink, then raise
        # it (square root): the un-mixed colour becomes a deeper shade of the
        # same ink, so a pale pink stroke stays a pink stroke on top of the
        # watermark instead of a pale speck, and over paper it composites back
        # to its original colour. Only genuinely coloured ink (light enough
        # and saturated) qualifies; dark text tinted by colour fringes does not.
        hue_paper = P - paper_l[..., None]
        hue_ink = ink - ink_l[..., None] - hue_paper
        hue_strength = np.sqrt((hue_ink * hue_ink).sum(axis=2))
        in_colour = (colour_zone[y0:y1] > 0) if colour_zone is not None else np.zeros(D.shape, bool)
        hue_ink_here = in_colour & (hue_strength >= 40) & (ink_top >= 100) & (ink_spread >= ink_top * .4) & (D >= 40)
        thin_ink = np.sqrt(np.where(by_colour >= .12, by_colour, 0))
        a = np.where(hue_ink_here, np.maximum(a, thin_ink), a)
        # Strongly coloured pixels (a logo, coloured text) are content even when
        # bright; the pale blotches JPEG adds around letters are not.
        # Saturation, not distance from paper: sub-pixel and JPEG fringes of dark
        # text are only mildly saturated, real colours (logos) strongly.
        chroma = C.max(axis=2) - C.min(axis=2) - (P.max(axis=2) - P.min(axis=2))
        strength = np.clip((chroma - 90) / 80, 0, 1)
        coloured = strength > a          # Its colour, not its darkness, makes it content.
        a = np.maximum(a, strength)
        a = np.where(zone & ink_known, a, 0)
        a = np.where(zone & (a < .12), 0, a)  # Faint specks are noise: the watermark covers them.
        # Solid letter cores keep their own pixels; thin coloured ink is
        # un-mixed instead, or a pale pink core would become a pale speck.
        solid_ink = glyph_core[y0:y1] & (a >= .5) & ~hue_ink_here
        # Figures and panels: rims are matted against the interior colour.
        hard_strip, core_strip = hard[y0:y1] > 0, core[y0:y1]
        fill, fill_known = estimate(core_strip.astype(np.float32), 9)
        Fh = fill - P
        Dh = np.sqrt((Fh * Fh).sum(axis=2))
        rim = np.where(Dh < 24, (d > np.maximum(2, Dh / 2)).astype(np.float32),
                       np.clip((d - 3) / np.maximum(Dh / 2 - 3, 1), 0, 1))
        a = np.where(hard_strip & fill_known, rim, np.where(hard_strip, np.maximum(a, d > 3), a))
        a = np.where(core_strip | solid_ink, 1, a)
        a = np.where(a < .06, 0, np.where(a > .94, 1, a))
        # Letter edges take the clean ink colour. Figure and panel rims are
        # un-mixed, G = (C - (1 - a) P) / a, which keeps their own colours.
        # Transparent pixels carry the estimated colour too, so viewer
        # resampling cannot blend paper into edges.
        rim_strip = hard_strip & fill_known
        unmixed = (C - (1 - a)[..., None] * P) / np.maximum(a, 1e-3)[..., None]
        # Coloured content keeps its own (un-mixed) colour; dark ink edges take
        # the clean ink colour.
        keep_own = (rim_strip | coloured | hue_ink_here) & (a > 0)
        edge_colour = np.where(keep_own[..., None], unmixed, np.where(rim_strip[..., None], fill, ink))
        known = ink_known | rim_strip
        out = np.where(((a < 1) & known)[..., None], np.clip(edge_colour, 0, 255), C)
        keep = slice(top - y0, top - y0 + min(strip, h - top))
        alpha[top:top + strip] = np.round(a[keep] * 255).astype(np.uint8)
        colour[top:top + strip] = out[keep].astype(np.uint8)
        backing[top:top + strip] = np.clip(P[keep], 0, 255).astype(np.uint8)
    return alpha, colour, backing


def analyze(image):
    """Classify a document raster and build its protected-content mask."""
    rgb = rgb_array(image)
    height, width = rgb.shape[:2]
    binary, flat, paper, gain = content_pixels(rgb)
    small, scale = work_copy(binary)
    tables, figures, lines = classify(small)
    # Cover anti-aliased glyph edges so no watermark fringe crosses letters.
    mask = cv2.dilate(binary, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    hard = np.zeros_like(mask)  # Whole figures and panels.

    def original(box, pad=0):
        x, y, w, h = box
        return (max(0, int(x / scale) - pad), max(0, int(y / scale) - pad),
                min(width, int(np.ceil((x + w) / scale)) + pad), min(height, int(np.ceil((y + h) / scale)) + pad))

    whole_figures = []  # Figures protected as whole rectangles (not line art).
    for box in figures:
        x0, y0, x1, y1 = original(box, 2)
        if line_art(flat, paper, original(box)):
            continue  # Ink on paper: its strokes are already protected pixel by pixel.
        mask[y0:y1, x0:x1] = hard[y0:y1, x0:x1] = 255
        whole_figures.append((x0, y0, x1, y1))

    def overlap(a, b):
        return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = lambda box: (box[2] - box[0]) * (box[3] - box[1])
    panels = []
    for x0, y0, x1, y1, shape in find_panels(flat, paper):
        box = (x0, y0, x1, y1)
        # Shaded table rows belong to their table, and flat areas inside a
        # photo to the photo; a "figure" that is just this fill is the panel.
        if any(overlap(box, original(table)) >= area(box) * .8 for table in tables):
            continue
        if any(overlap(box, original(figure)) >= area(box) * .8 and area(box) < area(original(figure)) * .8 for figure in figures):
            continue
        if any(overlap(box, parent) >= (x1 - x0) * (y1 - y0) * .95 for parent in panels):
            continue  # A nested card is already protected by its parent.
        # The whole panel, with its text and figures, stays above the watermark.
        grown = cv2.dilate(shape, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
        mask[y0:y1, x0:x1] |= grown
        hard[y0:y1, x0:x1] |= grown
        panels.append(box)

    stamps = []
    coloured = coloured_ink(flat, binary, paper)
    # Faded edges of coloured strokes; colour fringes of dark text are excluded.
    colour_zone = cv2.dilate(coloured_ink(flat, binary, paper, away_from_dark=True), np.ones((7, 7), np.uint8))
    for x0, y0, x1, y1, hull in find_stamps(coloured):
        box = (x0, y0, x1, y1)
        if any(overlap(box, block) >= area(box) * .8
               for block in whole_figures + [original(b) for b in tables] + panels):
            continue  # Already protected as part of a whole figure, table or panel.
        # A stamp is ink pressed onto the page: its strokes stay above the
        # watermark, the paper between them lets the watermark through. Inside
        # its outline every stroke, faint or crossing black text, is measured
        # along the stamp's hue.
        shape = np.zeros((height, width), np.uint8)
        cv2.fillConvexPoly(shape, hull, 255)
        shape = cv2.dilate(shape, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        colour_zone |= shape
        stamps.append(box)

    def inside_panel(box):
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return any(px0 <= cx <= px1 and py0 <= cy <= py1 for px0, py0, px1, py1 in panels)
    regions = []
    for kind, boxes in (('panel', panels), ('figure', [original(b) for b in figures] + stamps),
                        ('table', [original(b) for b in tables]), ('text', [original(b) for b in lines])):
        for box in boxes:
            if kind != 'panel' and inside_panel(box):
                continue  # Reported as part of its panel.
            x0, y0, x1, y1 = box
            regions.append({'kind': kind, 'x0': round(x0 / width, 4), 'y0': round(y0 / height, 4),
                            'x1': round(x1 / width, 4), 'y1': round(y1 / height, 4)})
    del flat, small  # Release detection copies before matting (memory-bounded workers).
    alpha, colour, backing = matte(rgb, paper, gain, binary, mask, hard, colour_zone)
    under = backing[alpha > 0][::997]  # A sample is enough for the typical colour.
    typical = np.median(under, axis=0) if len(under) else np.clip(paper, 0, 255)
    return Layout(mask=mask, regions=regions[:MAX_REGIONS], alpha=alpha, colour=colour, backing=backing,
                  paper='#%02x%02x%02x' % tuple(int(round(v)) for v in typical))
