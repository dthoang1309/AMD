"""Place an intact vector watermark between page paint and original objects."""
from io import BytesIO
import pikepdf
import pymupdf
from PIL import Image

from common.pdf import open_pdf, add_watermark, UnsupportedDocument
from common.image_layers import foreground_image
from common.image_text import png_bytes


def scan_foreground(page):
    """Separate a plain-background scan, without rasterizing native PDF pages."""
    paints = page.get_bboxlog()
    if not paints or any(kind != 'fill-image' for kind, _ in paints):
        return None
    if not any((pymupdf.Rect(bounds) & page.rect).get_area() >= page.rect.get_area() * .94
               for _, bounds in paints):
        return None
    scale = min(3, 2400 / max(page.rect.width, page.rect.height))
    raster = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes('png')
    try:
        return foreground_image(raster)
    except UnsupportedDocument as error:
        raise UnsupportedDocument(
            f'Scanned page {page.number + 1}: the background could not be separated reliably. '
            'Use a scan with a plain background.') from error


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
    data = normalized(source,[page_number])
    with pymupdf.open(stream=data) as document:
        scan = scan_foreground(document[page_number-1])
        if scan is not None:
            return scan
    with pikepdf.Pdf.open(BytesIO(data)) as pdf:
        page=pdf.pages[page_number-1]
        _,foreground=split_background(page)
        page.Contents=pdf.make_stream(foreground)
        buffer=BytesIO();pdf.save(buffer)
    with pymupdf.open(stream=buffer.getvalue()) as document:
        page=document[page_number-1]
        scale=min(2,2000/max(page.rect.width,page.rect.height))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=True).tobytes('png')


def watermark_pdf_layers(source, settings):
    with open_pdf(source) as original:
        selected=list(range(1,original.page_count+1)) if settings.page_scope=='all' else settings.pages
    data = normalized(source, selected)
    with pikepdf.Pdf.open(BytesIO(data)) as pdf, pymupdf.open(stream=data) as original:
        for number in selected:
            page=pdf.pages[number-1]
            scan = scan_foreground(original[number-1])
            background = b''
            if scan is None:
                background,foreground=split_background(page)
                page.Contents=pdf.make_stream(foreground)
            rect=pymupdf.Rect([float(v) for v in page.cropbox])
            with pymupdf.open() as blank:
                blank.new_page(width=rect.width,height=rect.height)
                stamp=add_watermark(blank.tobytes(),settings.model_copy(update={'layer':'front','page_scope':'all','pages':[]}))
            if scan is not None:
                # Retain the original scan below; place its foreground above the
                # whole vector watermark, using separate RGB/alpha to avoid halos.
                foreground = Image.open(BytesIO(scan)).convert('RGBA')
                with pymupdf.open(stream=stamp) as overlay:
                    overlay[0].insert_image(overlay[0].rect,
                        stream=png_bytes(foreground.convert('RGB')),
                        mask=png_bytes(foreground.getchannel('A')))
                    stamp = overlay.tobytes()
            with pikepdf.Pdf.open(BytesIO(stamp)) as watermark:
                if scan is None:
                    page.add_underlay(watermark.pages[0],pikepdf.Rectangle(*page.cropbox))
                else:
                    page.add_overlay(watermark.pages[0],pikepdf.Rectangle(*page.cropbox))
            if background:
                page.contents_add(background,prepend=True)
        result=BytesIO();pdf.save(result)
        return result.getvalue()
