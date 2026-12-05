"""Place an intact vector watermark between page paint and original objects."""
from io import BytesIO
import pikepdf
import pymupdf
from PIL import Image

from common.pdf import open_pdf, add_notes, add_watermark, UnsupportedDocument
from common.image_layers import insert_layer, png_bytes, raster_layers
from common.layout import MAX_REGIONS, Layout

pymupdf.no_recommend_layout()  # find_tables would otherwise print a hint to stdout.


def is_scan(page):
    """A full-page image, optionally with an invisible OCR text layer."""
    paints = page.get_bboxlog()
    images = [bounds for kind, bounds in paints if kind == 'fill-image']
    if not images or any(kind not in ('fill-image', 'ignore-text') for kind, _ in paints):
        return False
    return any((pymupdf.Rect(bounds) & page.rect).get_area() >= page.rect.get_area() * .94
               for bounds in images)


def scan_parts(page):
    """Classify and separate a plain-background scan into (foreground, backing,
    layout); native pages return None."""
    if not is_scan(page):
        return None
    scale = min(3, 2400 / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    try:
        return raster_layers(Image.frombytes('RGB', (pix.width, pix.height), pix.samples))
    except UnsupportedDocument as error:
        raise UnsupportedDocument(
            f'Scanned page {page.number + 1}: the background could not be separated reliably. '
            'Use a scan with a plain background.') from error


def scan_layers(page):
    parts = scan_parts(page)
    return None if parts is None else (png_bytes(parts[0]), parts[2].as_dict())


def scan_foreground(page):
    layers = scan_layers(page)
    return None if layers is None else layers[0]


def native_layout(page):
    """Report native text lines, ruled tables and figures; nothing is rasterized."""
    rect, area = page.rect, page.rect.get_area()
    regions = []

    def add(kind, bounds):
        bounds = pymupdf.Rect(bounds) & rect
        if not bounds.is_empty:
            regions.append({'kind': kind, 'x0': round(bounds.x0 / rect.width, 4), 'y0': round(bounds.y0 / rect.height, 4),
                            'x1': round(bounds.x1 / rect.width, 4), 'y1': round(bounds.y1 / rect.height, 4)})
    try:
        tables = [pymupdf.Rect(table.bbox) for table in page.find_tables(strategy='lines').tables]
    except Exception:  # Table detection is informational; layering never depends on it.
        tables = []
    images = []
    for info in page.get_image_info():
        bounds = pymupdf.Rect(info['bbox']) & rect
        if not bounds.is_empty and bounds.get_area() < area * .9:
            images.append(bounds)
    lines = [pymupdf.Rect(line['bbox']) for block in page.get_text('dict')['blocks'] if block['type'] == 0
             for line in block.get('lines', []) if ''.join(span['text'] for span in line['spans']).strip()]
    # A page-sized background fill would otherwise merge every drawing into one cluster.
    drawings = [item for item in page.get_drawings() if (pymupdf.Rect(item['rect']) & rect).get_area() < area * .9]
    inside = lambda inner, outer: (inner & outer).get_area() >= max(inner.get_area(), 1e-6) * .8
    # A filled card, callout or caption band holding text or images is one panel;
    # the vector watermark lies beneath its fill on export.
    panels = []
    for item in sorted(drawings, key=lambda item: -pymupdf.Rect(item['rect']).get_area()):
        bounds = pymupdf.Rect(item['rect']) & rect
        if item.get('fill') is None or bounds.is_empty or bounds.get_area() < area * .01:
            continue
        if any(inside(bounds, block) for block in tables + panels):
            continue  # Cell shading and nested cards belong to their parent.
        if any(inside(line, bounds) for line in lines) or any(inside(image, bounds) for image in images):
            panels.append(bounds)
    in_panel = lambda bounds: any(inside(bounds, panel) for panel in panels)
    figures = list(images)
    for bounds in page.cluster_drawings(drawings=drawings) if drawings else []:
        bounds = pymupdf.Rect(bounds) & rect
        if bounds.is_empty or not area * .004 <= bounds.get_area() < area * .9:
            continue
        if any((bounds & table).get_area() >= bounds.get_area() * .5 for table in tables):
            continue  # Table rules and cell shading belong to the table.
        if any((bounds & panel).get_area() >= bounds.get_area() * .8 for panel in panels):
            continue  # A panel's fill and the artwork inside it are one unit.
        figures.append(bounds)
    for kind, boxes in (('panel', panels), ('figure', figures), ('table', tables), ('text', lines)):
        for bounds in boxes:
            if kind == 'panel' or not in_panel(bounds):
                add(kind, bounds)
    return Layout(mask=None, regions=regions[:MAX_REGIONS]).as_dict()


def split_background(page):
    """Lift only a leading, axis-aligned, full-page solid rectangle fill."""
    instructions = list(pikepdf.parse_content_stream(page))
    matrix = pymupdf.Matrix(1,0,0,1,0,0)
    stack = []
    points = []
    simple = True
    solid = True
    background = b''
    crop = pymupdf.Rect([float(v) for v in page.cropbox])
    paints = {'S','s','f','F','f*','B','B*','b','b*','Do','sh','Tj','TJ',"'",'"','INLINE IMAGE'}
    def rectangle_bounds():
        xs = {round(p.x, 2) for p in points}
        ys = {round(p.y, 2) for p in points}
        if not simple or len(points) not in (4, 5) or len(xs) != 2 or len(ys) != 2:
            return None
        # Every edge must be axis-aligned; reject bow-tie/self-crossing paths.
        if any(a.x != b.x and a.y != b.y for a, b in zip(points, points[1:] + points[:1])):
            return None
        return pymupdf.Rect(min(xs), min(ys), max(xs), max(ys))
    for index, instruction in enumerate(instructions):
        operands, operator = instruction
        op = str(operator)
        if op == 'q':
            stack.append((pymupdf.Matrix(matrix),solid))
        elif op == 'Q':
            if not stack:
                break
            matrix,solid = stack.pop()
        elif op == 'cm':
            matrix = pymupdf.Matrix(*map(float,operands)) * matrix
        elif op == 'gs':
            state = page.Resources.get('/ExtGState', {}).get(operands[0], {})
            # Slide exporters explicitly set fully opaque alpha before the background.
            safe = bool(state) and all(str(key) in ('/Type', '/CA', '/ca') for key in state)
            safe = safe and all(float(state.get(key, 1)) == 1 for key in ('/CA', '/ca'))
            solid = solid and safe
        elif op in ('W', 'W*'):
            bounds = rectangle_bounds()
            # A full-page rectangular clip does not hide any visible background.
            solid = solid and bounds is not None and bounds.contains(crop)
        elif op in ('cs','sc','scn'):
            solid = False  # Do not guess patterns or non-device colors.
        elif op in ('g','rg','k'):
            pass
        elif op == 're':
            x,y,w,h = map(float,operands)
            if points: simple=False
            points = [pymupdf.Point(x,y)*matrix,pymupdf.Point(x+w,y)*matrix,
                      pymupdf.Point(x+w,y+h)*matrix,pymupdf.Point(x,y+h)*matrix]
        elif op in ('m','l'):
            points.append(pymupdf.Point(*map(float,operands))*matrix)
        elif op in ('c','v','y'):
            simple=False
        elif op == 'n':
            points=[];simple=True
        if op not in paints:
            continue
        bounds = rectangle_bounds()
        full = bounds is not None and (bounds & crop).get_area() >= crop.get_area() * .94
        if op in ('f','F','f*','B','B*','b','b*') and solid and full and not background:
            prefix = instructions[:index] + [([],pikepdf.Operator('f*' if '*' in op else 'f'))]
            background = b'q\n' + pikepdf.unparse_content_stream(prefix) + b'\n' + b'Q\n'*(len(stack)+1)
            instructions[index] = ([],pikepdf.Operator('s' if op.startswith('b') else 'S' if op.startswith('B') else 'n'))
            break
        break  # Only a leading background is safe to move below the watermark.
    return background, pikepdf.unparse_content_stream(instructions)


def normalized(source, selected):
    with open_pdf(source) as document:
        for number in selected:
            if number < 1 or number > document.page_count:
                raise UnsupportedDocument('A selected page does not exist.')
            document[number-1].remove_rotation()
        return document.tobytes()


def prepare_pdf_layers(source, page_number):
    """Return (foreground preview PNG, detected layout) for one page."""
    data = normalized(source,[page_number])
    with pymupdf.open(stream=data) as document:
        scan = scan_layers(document[page_number-1])
        if scan is not None:
            return scan
        layout = native_layout(document[page_number-1])
    with pikepdf.Pdf.open(BytesIO(data)) as pdf:
        page=pdf.pages[page_number-1]
        _,foreground=split_background(page)
        page.Contents=pdf.make_stream(foreground)
        buffer=BytesIO();pdf.save(buffer)
    with pymupdf.open(stream=buffer.getvalue()) as document:
        page=document[page_number-1]
        scale=min(2,2000/max(page.rect.width,page.rect.height))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=True).tobytes('png'), layout


def watermark_pdf_layers(source, settings):
    with open_pdf(source) as original:
        selected=list(range(1,original.page_count+1)) if settings.page_scope=='all' else settings.pages
    data = normalized(source, selected)
    with pikepdf.Pdf.open(BytesIO(data)) as pdf, pymupdf.open(stream=data) as original:
        for number in selected:
            page=pdf.pages[number-1]
            scan = scan_parts(original[number-1])
            background = b''
            if scan is None:
                background,foreground=split_background(page)
                page.Contents=pdf.make_stream(foreground)
            rect=pymupdf.Rect([float(v) for v in page.cropbox])
            with pymupdf.open() as blank:
                blank.new_page(width=rect.width,height=rect.height)
                stamp=add_watermark(blank.tobytes(),settings.model_copy(update={'page_scope':'all','pages':[],'note':None}))
            if scan is not None:
                # Retain the original scan below; paper backing goes beneath the
                # watermark and the matted foreground above the whole of it.
                foreground, backing, _ = scan
                with pymupdf.open(stream=stamp) as overlay:
                    insert_layer(overlay[0], backing, overlay=False)
                    insert_layer(overlay[0], foreground)
                    stamp = overlay.tobytes()
            with pikepdf.Pdf.open(BytesIO(stamp)) as watermark:
                if scan is None:
                    page.add_underlay(watermark.pages[0],pikepdf.Rectangle(*page.cropbox))
                else:
                    page.add_overlay(watermark.pages[0],pikepdf.Rectangle(*page.cropbox))
            if background:
                page.contents_add(background,prepend=True)
        result=BytesIO();pdf.save(result)
    # The note line is printed last, above the page content.
    return add_notes(result.getvalue(), settings)
