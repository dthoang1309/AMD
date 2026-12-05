from io import BytesIO

import cv2
import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common.contracts import WatermarkSettings
from common.image_layers import analyze_image, watermark_image_layers
from common.layout import analyze, content_pixels, line_art, rgb_array
from common.pdf_layers import is_scan, prepare_pdf_layers, watermark_pdf_layers

PAPER = (250, 249, 246)
TABLE = (80, 380, 1080, 620)       # 5 x 5 framed grid
FIGURE = (80, 700, 600, 1060)      # Blue/green artwork, never red


def font(size):
    return ImageFont.load_default(size=size)


def document_page(blur=0.0):
    image = Image.new('RGB', (1240, 1500), PAPER)
    draw = ImageDraw.Draw(image)
    draw.text((80, 60), 'Quarterly Report', font=font(64), fill=(20, 30, 60))
    for row in range(5):
        draw.text((80, 170 + row * 38), 'Plain paragraph text that must stay readable above.', font=font(26), fill=(40, 40, 40))
    x0, y0, x1, y1 = TABLE
    cw, ch = (x1 - x0) // 5, (y1 - y0) // 5
    draw.rectangle((x0, y0, x1, y0 + ch), fill=(215, 225, 240))
    for row in range(5):
        for column in range(5):
            draw.text((x0 + column * cw + 12, y0 + row * ch + 12), f'R{row}C{column}', font=font(20), fill='black')
    for i in range(6):
        draw.line((x0, y0 + i * ch, x1, y0 + i * ch), fill=(60, 60, 60), width=2)
        draw.line((x0 + i * cw, y0, x0 + i * cw, y1), fill=(60, 60, 60), width=2)
    fx0, fy0, fx1, fy1 = FIGURE
    for y in range(fy0, fy1):
        draw.line((fx0, y, fx1, y), fill=(40, 90 + (y - fy0) // 3, 200 - (y - fy0) // 4))
    draw.rectangle((fx0 + 300, fy0 + 40, fx0 + 480, fy0 + 120), fill=PAPER)  # Paper-coloured area inside the photo.
    draw.ellipse((fx0 + 40, fy0 + 150, fx0 + 220, fy0 + 330), fill=(20, 160, 90))
    for row in range(4):
        draw.text((80, 1140 + row * 38), 'Closing paragraph with ordinary readable text.', font=font(26), fill=(40, 40, 40))
    return image.filter(ImageFilter.GaussianBlur(blur)) if blur else image


def encoded(image, format, **options):
    buffer = BytesIO()
    image.save(buffer, format=format, **options)
    return buffer.getvalue()


def boxes(layout, kind, size):
    return [(r['x0'] * size[0], r['y0'] * size[1], r['x1'] * size[0], r['y1'] * size[1])
            for r in layout.regions if r['kind'] == kind]


def near(found, expected, tolerance=12):
    return all(abs(a - b) <= tolerance for a, b in zip(found, expected))


@pytest.mark.parametrize('format,options,blur', [('PNG', {}, 0), ('JPEG', {'quality': 55}, 0), ('JPEG', {'quality': 70}, 1.2)])
def test_classifies_text_framed_table_and_figure(format, options, blur):
    image = Image.open(BytesIO(encoded(document_page(blur), format, **options)))
    layout = analyze(image)
    tables, figures = boxes(layout, 'table', image.size), boxes(layout, 'figure', image.size)
    assert len(tables) == 1 and near(tables[0], TABLE)
    assert len(figures) == 1 and near(figures[0], FIGURE)
    text = boxes(layout, 'text', image.size)
    assert any(y0 < 80 and y1 > 110 for _, y0, _, y1 in text)  # The large heading.
    assert sum(1 for _, y0, _, _ in text if 160 <= y0 <= 360) == 5
    assert sum(1 for _, y0, _, _ in text if y0 >= 1130) == 4
    mask = layout.mask
    assert mask[790, 450] == 255                     # Paper-coloured part of the figure.
    assert mask[TABLE[1] + 70, TABLE[0] + 150] == 0  # Blank cell interior stays eligible.
    assert mask[TABLE[1] + 96, TABLE[0] + 100] == 255  # Table rule.
    assert mask[1400, 600] == 0                      # Empty paper.


def test_enhancement_recovers_faint_text_on_unevenly_lit_scan():
    width, height = 900, 600
    shade = np.linspace(255, 185, width, dtype=np.float32)[None, :].repeat(height, axis=0)
    image = Image.fromarray(np.stack([shade] * 3, axis=2).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for row in range(4):
        draw.text((60, 80 + row * 60), 'Faint scanned words survive', font=font(30), fill=(165, 165, 165))
    image = image.filter(ImageFilter.GaussianBlur(.8))
    layout = analyze(image)
    ink = np.asarray(image.convert('L')) < np.asarray(image.convert('L').filter(ImageFilter.MaxFilter(9))) - 40
    assert ink.sum() > 500
    assert (layout.mask[ink] == 255).mean() > .97
    assert (layout.mask[450:, :] == 255).mean() < .01   # Shaded paper is not content.
    assert layout.summary()['text'] == 4 and layout.summary()['figure'] == 0


def test_page_frame_is_neither_table_nor_figure():
    image = Image.new('RGB', (800, 1000), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 789, 989), outline='black', width=3)
    draw.text((60, 60), 'Framed letter text', font=font(28), fill='black')
    layout = analyze(image)
    assert layout.summary()['table'] == 0 and layout.summary()['figure'] == 0
    assert layout.mask[500, 400] == 0 and layout.mask[500, 11] == 255


@pytest.mark.parametrize('format', ['PNG', 'JPEG'])
def test_export_shows_watermark_only_below_content(format):
    page = document_page()
    source = encoded(page, format, **({'quality': 92} if format == 'JPEG' else {}))
    foreground, layout = analyze_image(source)
    assert layout['counts'] == {'text': layout['counts']['text'], 'table': 1, 'figure': 1, 'panel': 0}
    output = watermark_image_layers(source, WatermarkSettings(
        layer='under_image', text='COPYRIGHT', opacity=1, color='#ff0000', font_size=120, rotation=-60))
    with pymupdf.open(stream=output) as pdf:
        assert 'COPYRIGHT' in pdf[0].get_text()
        pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(page.width / pdf[0].rect.width, page.height / pdf[0].rect.height))
        rendered = np.asarray(Image.frombytes('RGB', (pix.width, pix.height), pix.samples).resize(page.size)).astype(int)
    red = (rendered[..., 0] > 180) & (rendered[..., 1] < 90) & (rendered[..., 2] < 90)
    assert red.sum() > 2000                          # Watermark is visible on paper.
    fx0, fy0, fx1, fy1 = FIGURE
    assert not red[fy0 + 3:fy1 - 3, fx0 + 3:fx1 - 3].any()  # Figure fully above it.
    x0, y0, x1, y1 = TABLE
    assert red[y0 + 3:y1 - 3, x0 + 3:x1 - 3].any()   # Blank cells show it beneath the grid.
    original = np.asarray(Image.open(BytesIO(source)).convert('RGB')).astype(int)
    glyphs = np.asarray(page.convert('L')) < 120
    assert np.abs(rendered[glyphs] - original[glyphs]).max(axis=1).mean() < 12  # Ink untouched.


def scan_pdf(invisible_text):
    image = document_page()
    with pymupdf.open() as document:
        page = document.new_page(width=620, height=750)
        page.insert_image(page.rect, stream=encoded(image, 'PNG'))
        if invisible_text:
            page.insert_text((40, 40), 'Quarterly Report', render_mode=3)
        return document.tobytes()


@pytest.mark.parametrize('invisible_text', [False, True])
def test_ocr_scans_use_raster_layers_instead_of_hiding_watermark(invisible_text):
    source = scan_pdf(invisible_text)
    with pymupdf.open(stream=source) as document:
        assert is_scan(document[0])
    preview, layout = prepare_pdf_layers(source, 1)
    assert layout['counts']['table'] == 1 and layout['counts']['figure'] == 1
    result = watermark_pdf_layers(source, WatermarkSettings(
        layer='under_content', text='SCAN', opacity=1, color='#ff0000', font_size=120, rotation=0))
    with pymupdf.open(stream=result) as document:
        if invisible_text:
            assert 'Quarterly Report' in document[0].get_text()  # OCR text layer retained.
        pix = document[0].get_pixmap()
        rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).astype(int)
    assert ((rgb[..., 0] > 180) & (rgb[..., 1] < 90) & (rgb[..., 2] < 90)).sum() > 200


def test_native_pdf_layout_reports_regions_without_stdout(capsys):
    with pymupdf.open() as document:
        page = document.new_page(width=600, height=800)
        page.draw_rect(page.rect, fill=(.97, .98, 1), color=None)  # Must not merge every drawing.
        page.draw_rect((380, 560, 560, 700), fill=(.05, .1, .2), color=None)
        page.insert_text((50, 60), 'Native heading', fontsize=24)
        for i in range(5):
            page.draw_line((50, 120 + i * 30), (450, 120 + i * 30))
            page.draw_line((50 + i * 100, 120), (50 + i * 100, 240))
        page.insert_text((60, 140), 'cell', fontsize=11)
        page.insert_image((60, 300, 360, 500), stream=encoded(Image.new('RGB', (60, 40), 'green'), 'PNG'))
        source = document.tobytes()
    preview, layout = prepare_pdf_layers(source, 1)
    assert Image.open(BytesIO(preview)).mode == 'RGBA'
    assert layout['counts']['table'] == 1 and layout['counts']['figure'] == 2 and layout['counts']['text'] >= 2
    assert capsys.readouterr().out == ''


SLIDE_PAPER = (250, 251, 254)
CARD = (500, 330, 1100, 740)       # White card: title plus diagram, 5 levels from paper.
BAND = (70, 780, 1530, 820)        # Rounded grey caption band, about 10 levels from paper.


def slide_page():
    image = Image.new('RGB', (1600, 900), SLIDE_PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1599, 14), fill=(8, 124, 140))  # Decorative stripe.
    draw.text((70, 100), 'What is CQRS?', font=font(48), fill=(20, 32, 60))
    draw.text((100, 220), 'Commands change state; queries read state.', font=font(32), fill=(20, 32, 60))
    draw.rectangle(CARD, fill='white')
    draw.text((700, 360), 'CQRS Pattern', font=font(32), fill=(30, 30, 30))
    draw.rounded_rectangle((540, 450, 650, 690), 8, fill=(192, 0, 0))
    draw.rounded_rectangle((710, 450, 880, 580), 8, fill=(143, 206, 223))
    draw.rounded_rectangle((930, 470, 1065, 715), 20, fill=(68, 120, 188))
    draw.rounded_rectangle(BAND, 12, fill=(240, 244, 248))
    draw.text((100, 790), 'The separation is logical: databases and queues are optional.', font=font(20), fill=(20, 20, 20))
    return image


@pytest.mark.parametrize('format,options', [('PNG', {}), ('JPEG', {'quality': 70})])
def test_colour_panels_keep_their_text_and_figures_together(format, options):
    image = Image.open(BytesIO(encoded(slide_page(), format, **options)))
    layout = analyze(image)
    panels = boxes(layout, 'panel', image.size)
    assert len(panels) == 2
    # Boxes may extend a few pixels past the fill: they cover its anti-aliased edge.
    assert any(near(panel, CARD, 10) for panel in panels) and any(near(panel, BAND, 10) for panel in panels)
    # Contents are reported as part of their panel, not as separate items.
    assert layout.summary()['figure'] == 0
    assert not [box for box in boxes(layout, 'text', image.size) if 330 <= box[1] <= 820]
    assert layout.summary()['text'] == 2  # The two lines on the paper; the stripe is not text.
    for x0, y0, x1, y1 in (CARD, BAND):
        assert (layout.mask[y0 + 1:y1 - 1, x0 + 12:x1 - 12] == 255).all()
    assert layout.mask[600, 300] == 0 and layout.mask[860, 800] == 0  # Paper stays eligible.


def test_soft_shading_and_jpeg_noise_are_not_panels():
    image = Image.new('RGB', (1200, 900), SLIDE_PAPER)
    blob = Image.new('L', image.size, 0)
    ImageDraw.Draw(blob).ellipse((300, 200, 800, 650), fill=255)
    tinted = Image.new('RGB', image.size, (238, 241, 248))
    image = Image.composite(tinted, image, blob.filter(ImageFilter.GaussianBlur(90)))
    ImageDraw.Draw(image).text((80, 80), 'Soft vignette, no box', font=font(32), fill='black')
    layout = analyze(Image.open(BytesIO(encoded(image, 'JPEG', quality=50))))
    assert layout.summary()['panel'] == 0
    assert (layout.mask[300:600, 400:700] == 255).mean() < .01


@pytest.mark.parametrize('format', ['PNG', 'JPEG'])
def test_export_keeps_watermark_beneath_panels(format):
    source = encoded(slide_page(), format, **({'quality': 85} if format == 'JPEG' else {}))
    output = watermark_image_layers(source, WatermarkSettings(
        layer='under_image', text='COPYRIGHT', opacity=1, color='#00ff00', font_size=120, rotation=-25))
    with pymupdf.open(stream=output) as pdf:
        pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(1600 / pdf[0].rect.width, 900 / pdf[0].rect.height))
        rendered = np.asarray(Image.frombytes('RGB', (pix.width, pix.height), pix.samples).resize((1600, 900))).astype(int)
    green = (rendered[..., 1] > 200) & (rendered[..., 0] < 80) & (rendered[..., 2] < 80)  # The slide has red art.
    assert green.sum() > 2000                                 # Visible on the paper.
    for x0, y0, x1, y1 in (CARD, BAND):
        assert not green[y0 + 3:y1 - 3, x0 + 14:x1 - 14].any()  # Never over a panel.


def test_native_pdf_reports_filled_panels():
    with pymupdf.open() as document:
        page = document.new_page(width=800, height=450)
        page.draw_rect((250, 160, 550, 370), fill=(1, 1, 1), color=None)
        page.insert_text((300, 200), 'CQRS Pattern', fontsize=18)
        page.draw_rect((280, 230, 340, 350), fill=(.75, 0, 0), color=None)
        page.draw_rect((30, 390, 770, 412), fill=(.94, .95, .97), color=None)
        page.insert_text((45, 405), 'The separation is logical.', fontsize=11)
        page.insert_text((40, 60), 'What is CQRS?', fontsize=28)
        source = document.tobytes()
    _, layout = prepare_pdf_layers(source, 1)
    assert layout['counts'] == {'text': 1, 'table': 0, 'figure': 0, 'panel': 2}


def fringed_text_page():
    """Anti-aliased dark text with sub-pixel colour fringes, as in slide screenshots."""
    image = Image.new('RGB', (1400, 700), SLIDE_PAPER)
    draw = ImageDraw.Draw(image)
    draw.text((60, 60), 'What is CQRS? ili', font=font(64), fill=(20, 32, 60))
    for row in range(5):
        draw.text((80, 220 + row * 70), 'CQRS separates the model used to change state from the read model.',
                  font=font(36), fill=(20, 32, 60))
    r, g, b = image.split()
    shift = lambda band, dx: Image.fromarray(np.roll(np.asarray(band), dx, axis=1))
    return Image.merge('RGB', (shift(r, 1), g, shift(b, -1)))


def composite(image, layout, underneath):
    """Export order: original, paper backing, watermark (`underneath`), foreground."""
    base = image.convert('RGBA')
    backing = Image.fromarray(np.dstack([layout.backing, np.where(layout.alpha > 0, 255, 0).astype(np.uint8)]), 'RGBA')
    base.alpha_composite(backing)
    if underneath is not None:
        base.alpha_composite(underneath)
    base.alpha_composite(Image.fromarray(np.dstack([layout.colour, layout.alpha]), 'RGBA'))
    return np.asarray(base.convert('RGB')).astype(int)


@pytest.mark.parametrize('format,options', [('PNG', {}), ('JPEG', {'quality': 90})])
def test_letter_edges_have_no_paper_halo_over_the_watermark(format, options):
    image = Image.open(BytesIO(encoded(fringed_text_page(), format, **options))).convert('RGB')
    layout = analyze(image)
    original = np.asarray(image).astype(int)
    ink = np.abs(original - SLIDE_PAPER).max(axis=2) >= 25
    ring = cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~ink
    yellow = Image.new('RGBA', image.size, (255, 200, 16, 255))
    result = composite(image, layout, yellow)
    pale = np.abs(result - SLIDE_PAPER).max(axis=2) < 40
    # Edges blend into the watermark: no paper ring (the old binary mask left one
    # on most edge pixels).
    assert ring.sum() > 1000 and (ring & pale).sum() <= ring.sum() * .001
    solid = np.asarray(image.convert('L')) < 80
    assert np.abs(result[solid] - original[solid]).max(axis=1).mean() < 6  # Letter bodies unchanged.


@pytest.mark.parametrize('format,options', [('PNG', {}), ('JPEG', {'quality': 90})])
def test_matting_reproduces_the_original_where_no_watermark_lies(format, options):
    image = Image.open(BytesIO(encoded(fringed_text_page(), format, **options))).convert('RGB')
    layout = analyze(image)
    result = composite(image, layout, None)
    luma = lambda rgb: rgb @ np.array([.299, .587, .114])
    difference = np.abs(luma(result) - luma(np.asarray(image).astype(int)))
    # Edge brightness is kept exactly; sub-pixel colour fringes become clean ink.
    assert difference.mean() < .3 and np.percentile(difference, 99.9) <= 10


def test_small_gaps_inside_letters_stay_transparent():
    image = Image.new('RGB', (400, 300), SLIDE_PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 80, 108, 88), fill=(20, 32, 60))    # The dot of an "i"...
    draw.rectangle((100, 91, 108, 200), fill=(20, 32, 60))   # ...two pixels above its stem.
    draw.text((180, 100), 'text', font=font(48), fill=(20, 32, 60))
    layout = analyze(image)
    assert (layout.alpha[89:91, 101:108] == 0).all()
    assert layout.alpha[85, 104] == 255 and layout.alpha[150, 104] == 255


PICTURE = (100, 275, 855, 660)     # Pasted picture: white frame, hatched background.
TALL_BAND = (70, 780, 1530, 822)   # Caption band almost filled by its text.


def framed_picture_slide():
    image = Image.new('RGB', (1600, 880), (251, 250, 255))
    draw = ImageDraw.Draw(image)
    draw.text((70, 110), 'Consistency', font=font(48), fill=(20, 32, 60))
    x0, y0, x1, y1 = PICTURE
    draw.rectangle(PICTURE, fill='white')
    hatch = Image.new('RGB', (x1 - x0 - 24, y1 - y0 - 24), 'white')   # Light diagonal hatch inside the frame.
    hatch_draw = ImageDraw.Draw(hatch)
    for offset in range(-hatch.height, hatch.width, 6):
        hatch_draw.line((offset, hatch.height, offset + hatch.height, 0), fill=(238, 238, 238), width=1)
    image.paste(hatch, (x0 + 12, y0 + 12))
    draw.line((250, 420, 380, 525), fill=(60, 70, 85), width=5)
    draw.text((290, 405), 'Retrieve data', font=font(20), fill=(90, 90, 90))
    draw.rectangle((385, 530, 560, y1 - 12), fill=(200, 225, 250))   # Drawn right to the frame.
    for row in range(4):
        draw.text((880, 320 + row * 40), 'Plain paragraph text on the slide background.', font=font(26), fill=(30, 30, 30))
    draw.rounded_rectangle(TALL_BAND, 12, fill=(240, 243, 248))
    draw.text((100, 784), 'This lag occurs only if the chosen architecture propagates updates.', font=font(32), fill=(20, 20, 20))
    return image


@pytest.mark.parametrize('format,options', [('PNG', {}), ('JPEG', {'quality': 80})])
def test_framed_picture_and_tall_text_band_are_whole_panels(format, options):
    image = Image.open(BytesIO(encoded(framed_picture_slide(), format, **options))).convert('RGB')
    layout = analyze(image)
    panels = boxes(layout, 'panel', image.size)
    assert len(panels) == 2 and layout.summary()['figure'] == 0
    assert any(near(panel, PICTURE, 10) for panel in panels) and any(near(panel, TALL_BAND, 10) for panel in panels)
    for x0, y0, x1, y1 in (PICTURE, TALL_BAND):
        assert (layout.mask[y0 + 1:y1, x0 + 14:x1 - 13] == 255).all()   # Frame, hatch and contents.
    assert layout.mask[720, 900] == 0 and layout.mask[230, 500] == 0      # Paper stays eligible.


def test_jpeg_noise_around_letters_stays_under_the_watermark():
    image = Image.open(BytesIO(encoded(fringed_text_page(), 'JPEG', quality=70))).convert('RGB')
    layout = analyze(image)
    original = np.asarray(image).astype(int)
    letters = np.asarray(fringed_text_page().convert('L')) < 200       # True glyph shapes.
    near_letters = cv2.dilate(letters.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0   # Edges and fringes.
    noise = (np.abs(original - SLIDE_PAPER).max(axis=2) >= 6) & ~near_letters
    assert noise.sum() > 500                           # JPEG ringing and colour blotches exist...
    assert (layout.alpha[noise] > 0).mean() < .02      # ...but are left under the watermark.
    result = composite(image, layout, Image.new('RGBA', image.size, (255, 200, 16, 255)))
    pale = np.abs(result - SLIDE_PAPER).max(axis=2) < 60
    assert (pale & ~letters).sum() < 40                # No pale or white specks over the logo.


def scanned_line_drawing():
    """A black-and-white scan: outlined map shapes, stippled land, labels and dirt."""
    image = Image.new('RGB', (900, 1100), 'white')
    draw = ImageDraw.Draw(image)
    draw.text((60, 50), 'Indonesia overview.', font=font(40), fill='black')
    draw.polygon([(120, 300), (430, 250), (520, 420), (380, 620), (150, 560)], outline='black', width=3)
    draw.polygon([(520, 650), (780, 600), (820, 860), (560, 900)], outline='black', width=3)
    for y in range(320, 540, 5):                     # Stippled shading inside the first shape.
        for x in range(170, 400, 5):
            if (x * 7 + y * 3) % 11 < 4:
                draw.point((x, y), fill='black')
    draw.text((600, 700), 'Java Sea.', font=font(24), fill='black')
    rng = np.random.default_rng(7)
    for x, y in rng.integers((40, 150), (860, 1060), size=(60, 2)):   # Isolated scan dirt.
        if not (100 <= x <= 840 and 230 <= y <= 920):
            draw.rectangle((int(x), int(y), int(x) + 1, int(y) + 1), fill='black')
    return image


@pytest.mark.parametrize('format,options', [('PNG', {}), ('JPEG', {'quality': 75})])
def test_line_art_is_protected_stroke_by_stroke_and_scan_dirt_is_not(format, options):
    drawing = scanned_line_drawing()
    image = Image.open(BytesIO(encoded(drawing, format, **options))).convert('RGB')
    layout = analyze(image)
    assert layout.summary()['figure'] >= 1
    inside = layout.alpha[400:500, 420:470]           # White paper inside the first map shape.
    assert (inside == 0).mean() > .9                   # The watermark shows there...
    strokes = np.asarray(drawing.convert('L')) < 100
    outside = np.ones(strokes.shape, bool); outside[100:930, 90:850] = False; outside[:120, :] = False
    dirt = strokes & outside
    lines = strokes & ~outside
    lines[315:545, 165:405] = False                    # Single-pixel stipple counts as compression specks.
    assert (layout.alpha[lines] > 0).mean() > .97      # ...while outlines and labels stay above it.
    assert dirt.sum() > 30 and (layout.alpha[dirt] > 0).mean() < .1   # Scan dirt goes under it.
    period = layout.alpha[60:100, 60:500]
    assert (period > 0).sum() > 100                    # The heading, with its full stop, is kept.


def test_photographs_still_stay_whole_above_the_watermark():
    layout = analyze(document_page())
    fx0, fy0, fx1, fy1 = FIGURE
    assert (layout.alpha[fy0 + 3:fy1 - 3, fx0 + 3:fx1 - 3] == 255).all()


def high_resolution_form():
    """A phone-photo style form: grey paper, dotted leader lines, a red stamp and dust."""
    image = Image.new('RGB', (3600, 2400), (229, 228, 228))
    draw = ImageDraw.Draw(image)
    for row in range(6):
        y = 700 + row * 230
        draw.text((300, y - 60), f'Field {row + 1}:', font=font(70), fill=(25, 25, 25))
        for x in range(900, 3300, 22):                   # A dotted leader line of separate dots.
            draw.ellipse((x, y, x + 9, y + 9), fill=(40, 40, 40))
    draw.ellipse((150, 150, 650, 650), outline=(170, 30, 45), width=18)   # Red round seal.
    draw.text((280, 360), 'SEAL', font=font(90), fill=(170, 30, 45))
    for x, y in ((1700, 300), (2600, 450), (3300, 2250), (500, 2200)):    # Isolated scan dust.
        draw.ellipse((x, y, x + 8, y + 8), fill=(60, 60, 60))
    return image


def test_dotted_leader_lines_stay_above_the_watermark_but_lone_dust_does_not():
    image = high_resolution_form()
    layout = analyze(image)
    gray = np.asarray(image.convert('L')).astype(int)
    dots = np.zeros(gray.shape, bool)
    for row in range(6):
        y = 700 + row * 230
        dots[y:y + 10, 900:3310] = True
    dots &= gray < 120
    assert dots.sum() > 5000
    assert (layout.alpha[dots] > 0).mean() > .99           # Every dot of every leader line is kept.
    for x, y in ((1700, 300), (2600, 450), (3300, 2250), (500, 2200)):
        assert (layout.alpha[y:y + 9, x:x + 9] == 0).all()  # Lone dust goes under the watermark.
    rgb = np.asarray(image).astype(int)
    seal = (rgb[..., 0] - np.maximum(rgb[..., 1], rgb[..., 2]) > 80)
    assert (layout.alpha[seal] > 0).mean() > .99            # The red seal's ink stays above it,
    assert (layout.alpha[220:330, 330:480] == 0).all()     # the paper inside the seal does not.
    assert any(r['kind'] == 'figure' and r['x0'] < .05 and r['y1'] < .3 for r in layout.regions)


def paper_away_from(ink, gap):
    """Paper pixels at least ``gap`` pixels from any ink."""
    return cv2.distanceTransform((~ink).astype(np.uint8), cv2.DIST_L2, 3) > gap


def test_red_seal_over_black_text_keeps_its_ink_above_but_lets_the_watermark_through_its_paper():
    image = Image.new('RGB', (2000, 1400), (231, 230, 228))
    draw = ImageDraw.Draw(image)
    for row in range(5):
        draw.text((200, 300 + row * 120), 'Can cu ......... gio ......... ngay .........', font=font(60), fill=(30, 30, 30))
    draw.ellipse((120, 220, 620, 720), outline=(165, 35, 50), width=16)
    draw.ellipse((200, 300, 540, 640), outline=(165, 35, 50), width=10)
    draw.regular_polygon((370, 470, 90), 5, fill=(165, 35, 50))
    layout = analyze(image)
    rgb = np.asarray(image).astype(int)
    red = rgb[..., 0] - np.maximum(rgb[..., 1], rgb[..., 2]) > 80
    black = rgb.max(axis=2) < 80
    inside = np.zeros(red.shape, bool)
    inside[230:710, 130:610] = True
    assert (layout.alpha[red] > 0).mean() > .99              # Seal strokes stay above the watermark,
    assert (layout.alpha[black & inside] > 0).mean() > .99   # so does the black text it crosses,
    paper = paper_away_from(red | black, 6) & inside
    assert paper.sum() > 50000
    assert (layout.alpha[paper] == 0).mean() > .99           # and its paper lets the watermark through.
    assert (layout.alpha[1000:1300, 1500:1900] == 0).all()   # Plain paper elsewhere stays eligible.
    assert layout.summary()['figure'] >= 1                   # The seal is still reported.
    fringed = analyze(fringed_text_page())                   # Thin colour fringes form no stamp.
    assert fringed.summary()['figure'] == 0


def test_a_blurred_rectangular_stamp_is_ink_on_paper_but_a_photograph_is_not():
    image = Image.new('RGB', (3600, 2400), (228, 227, 227))
    draw = ImageDraw.Draw(image)
    draw.rectangle((1400, 900, 2400, 1100), outline=(185, 50, 70), width=6)
    draw.text((1430, 940), 'TRAT TU ATGT DUONG', font=font(110), fill=(185, 50, 70), stroke_width=2, stroke_fill=(185, 50, 70))
    buffer = BytesIO()
    image.filter(ImageFilter.GaussianBlur(3)).save(buffer, 'JPEG', quality=50)   # A soft phone photo.
    binary, flat, paper, _ = content_pixels(rgb_array(Image.open(buffer).convert('RGB')))
    # Over a fifth of the box is blurred mid-tones, yet every one lies on a
    # thin stroke beside paper: the paper inside must let the watermark through.
    assert line_art(flat, paper, (1395, 895, 2405, 1105))
    binary, flat, paper, _ = content_pixels(rgb_array(document_page()))
    assert not line_art(flat, paper, FIGURE)                  # A photograph stays one unit.


def test_photo_glare_and_pale_colour_halos_are_not_content():
    image = Image.new('RGB', (2400, 1600), (219, 217, 218))
    draw = ImageDraw.Draw(image)
    draw.text((300, 300), 'Text on the page', font=font(80), fill=(30, 30, 30))
    draw.ellipse((1500, 700, 1560, 760), fill=(255, 249, 225))   # Glare, lighter than the paper.
    draw.ellipse((1700, 700, 1760, 760), fill=(252, 195, 198))   # A pale pink smear.
    layout = analyze(image.filter(ImageFilter.GaussianBlur(1)))
    assert (layout.alpha[690:770, 1490:1770] == 0).all()
