"""Conservative flat-background masks; original PDF content stays untouched."""
from collections import Counter
from io import BytesIO

import pymupdf
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from common.pdf import UnsupportedDocument, open_pdf, source_to_pdf, add_watermark
from common.image_text import png_bytes


def background_mask(image):
    image = image.convert('RGB')
    # Estimate paper color from the perimeter rather than a large central figure.
    small = image.copy()
    small.thumbnail((600, 600))
    w, h = small.size
    border = [small.getpixel((x,y)) for x in range(w) for y in (0,h-1)]
    border += [small.getpixel((x,y)) for y in range(h) for x in (0,w-1)]
    bucket = Counter(tuple(c // 16 for c in pixel) for pixel in border).most_common(1)[0][0]
    samples = [p for p in border if tuple(c // 16 for c in p) == bucket]
    color = tuple(round(sum(p[i] for p in samples) / len(samples)) for i in range(3))
    difference = ImageChops.difference(image, Image.new('RGB', image.size, color))
    r,g,b = difference.split()
    candidate = ImageChops.lighter(ImageChops.lighter(r,g),b).point(lambda value: 255 if value <= 12 else 0)
    # Only connected paper is eligible; enclosed boxes/frames stay protected.
    reduced = candidate.resize(small.size, Image.Resampling.BOX).point(lambda value: 255 if value == 255 else 0)
    padded = Image.new('L',(w+2,h+2),255)
    padded.paste(reduced,(1,1))
    ImageDraw.floodfill(padded,(0,0),128)
    connected = padded.crop((1,1,w+1,h+1)).point(lambda value: 255 if value == 128 else 0)
    allowed = ImageChops.darker(candidate, connected.resize(image.size, Image.Resampling.NEAREST))
    allowed = allowed.filter(ImageFilter.MinFilter(3))
    if allowed.histogram()[255] < image.width * image.height * .03:
        raise UnsupportedDocument('No clear flat page background was found. Use a document with a plain background; photos and complex backgrounds are not supported.')
    return allowed


def page_mask(page):
    scale = min(2, 2000 / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale,scale), alpha=False)
    image = Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
    allowed = background_mask(image)
    draw = ImageDraw.Draw(allowed)
    # Native PDF object bounds also protect white interiors of images and figures.
    bounds = [item['bbox'] for item in page.get_image_info()]
    bounds += [item['rect'] for item in page.get_drawings()]
    for bounds_rect in bounds:
        rect = pymupdf.Rect(bounds_rect) & page.rect
        if rect.is_empty or rect.get_area() >= page.rect.get_area() * .9:
            continue  # Full-page scans/background fills use pixel segmentation.
        draw.rectangle((max(0, int(rect.x0*scale)-2), max(0,int(rect.y0*scale)-2),
                        min(pix.width-1,int(rect.x1*scale)+2),min(pix.height-1,int(rect.y1*scale)+2)),fill=0)
    return allowed


def prepare_background(source, page_number):
    with open_pdf(source_to_pdf(source)) as document:
        if not 1 <= page_number <= document.page_count:
            raise UnsupportedDocument('The selected preview page does not exist.')
        page = document[page_number-1]
        page.remove_rotation()
        allowed = page_mask(page)
        mask = Image.new('RGBA', allowed.size, 'white')
        mask.putalpha(allowed)
        return png_bytes(mask)


def watermark_background(source, settings):
    with open_pdf(source_to_pdf(source)) as document:
        if any(number > document.page_count for number in settings.pages):
            raise UnsupportedDocument('A selected page does not exist.')
        for number, page in enumerate(document):
            if settings.page_scope != 'all' and number+1 not in settings.pages:
                continue
            page.remove_rotation()
            allowed = page_mask(page)
            # Rasterize only the new watermark, never original PDF text or artwork.
            with pymupdf.open() as blank:
                blank.new_page(width=page.rect.width,height=page.rect.height)
                watermark = add_watermark(blank.tobytes(), settings.model_copy(update={
                    'layer':'front','page_scope':'all','pages':[],
                }))
            with pymupdf.open(stream=watermark) as stamp:
                pix = stamp[0].get_pixmap(matrix=pymupdf.Matrix(allowed.width/page.rect.width,allowed.height/page.rect.height),alpha=True)
                rgba = Image.frombytes('RGBA',(pix.width,pix.height),pix.samples)
                # MuPDF alpha pixels are premultiplied; recover straight color before PNG encoding.
                color = tuple(int(settings.color[i:i+2],16) for i in (1,3,5))
                overlay = Image.new('RGBA',allowed.size,color+(0,))
                alpha = rgba.getchannel('A').resize(allowed.size)
                overlay.putalpha(ImageChops.multiply(alpha,allowed))
                page.insert_image(page.rect,stream=png_bytes(overlay),overlay=True)
        return document.tobytes(garbage=3,deflate=True)
