"""Render private logo/image templates with optional native text captions."""
import math
from io import BytesIO
import pymupdf
from PIL import Image, ImageOps
from common import fonts, placement
from common.pdf import UnsupportedDocument, inspect_image, rgb


def png(image):
    output = BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


def insert_image_stamp(page, settings):
    if not settings._asset_bytes:
        raise UnsupportedDocument('Template image is unavailable. Upload it again.')
    inspect_image(settings._asset_bytes)
    with Image.open(BytesIO(settings._asset_bytes)) as original:
        image = ImageOps.exif_transpose(original).convert('RGBA')
    if not .01 <= image.width / image.height <= 100:
        raise UnsupportedDocument('This template image is too narrow or wide.')
    # Bound processing memory while retaining sufficient logo detail.
    image.thumbnail((1600, 1600))
    width = settings.image_width
    image_height = width * image.height / image.width
    font = fonts.font()
    caption_size = min(settings.font_size, width / max(font.text_length(settings.text, fontsize=1), 1))
    caption_height = caption_size * (font.ascender - font.descender)
    height = image_height + (8 + caption_height if settings.kind == 'image_text' else 0)
    alpha = image.getchannel('A').point(lambda value: round(value * settings.opacity))
    with pymupdf.open() as stamp:
        p = stamp.new_page(width=width, height=height)
        p.insert_image(pymupdf.Rect(0, 0, width, image_height), stream=png(image.convert('RGB')), mask=png(alpha))
        if settings.kind == 'image_text':
            text_width = font.text_length(settings.text, fontsize=caption_size)
            p.insert_text(((width-text_width)/2, image_height+8+font.ascender*caption_size),
                          settings.text, fontname=fonts.register(p), fontsize=caption_size,
                          color=rgb(settings.color), fill_opacity=settings.opacity)
        angle = math.radians(settings.rotation)
        bw = abs(width*math.cos(angle)) + abs(height*math.sin(angle))
        bh = abs(width*math.sin(angle)) + abs(height*math.cos(angle))
        rect = page.rect
        scale = placement.fit_scale(rect, bw, bh)
        bw *= scale
        bh *= scale
        cx, cy = placement.centre(rect, bw, bh, settings)
        page.show_pdf_page(pymupdf.Rect(cx-bw/2,cy-bh/2,cx+bw/2,cy+bh/2), stamp, 0,
                           rotate=settings.rotation)
