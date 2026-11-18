"""Render private logo/image templates with optional native text captions."""
import math
from io import BytesIO
import pymupdf
from PIL import Image, ImageOps
from common.pdf import UnsupportedDocument, inspect_image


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
    font = pymupdf.Font('helv')
    caption_size = min(settings.font_size, width / max(font.text_length(settings.text, fontsize=1), 1))
    caption_height = caption_size * (font.ascender - font.descender)
    height = image_height + (8 + caption_height if settings.kind == 'image_text' else 0)
    alpha = image.getchannel('A').point(lambda value: round(value * settings.opacity))
    with pymupdf.open() as stamp:
        p = stamp.new_page(width=width, height=height)
        p.insert_image(pymupdf.Rect(0, 0, width, image_height), stream=png(image.convert('RGB')), mask=png(alpha))
        if settings.kind == 'image_text':
            color = tuple(int(settings.color[i:i+2], 16) / 255 for i in (1, 3, 5))
            text_width = font.text_length(settings.text, fontsize=caption_size)
            p.insert_text(((width-text_width)/2, image_height+8+font.ascender*caption_size),
                          settings.text, fontsize=caption_size, color=color, fill_opacity=settings.opacity)
        angle = math.radians(settings.rotation)
        bw = abs(width*math.cos(angle)) + abs(height*math.sin(angle))
        bh = abs(width*math.sin(angle)) + abs(height*math.cos(angle))
        rect = page.rect
        scale = min(1, (rect.width-48)/bw, (rect.height-48)/bh)
        bw *= scale
        bh *= scale
        cx, cy = rect.width/2, rect.height/2
        if settings.position == 'top': cy = 24+bh/2
        if settings.position == 'bottom': cy = rect.height-24-bh/2
        if settings.position == 'left': cx = 24+bw/2
        if settings.position == 'right': cx = rect.width-24-bw/2
        if settings.position == 'custom':
            cx = max(24+bw/2, min(rect.width-24-bw/2, rect.width*settings.position_x/100))
            cy = max(24+bh/2, min(rect.height-24-bh/2, rect.height*settings.position_y/100))
        page.show_pdf_page(pymupdf.Rect(cx-bw/2,cy-bh/2,cx+bw/2,cy+bh/2), stamp, 0,
                           rotate=settings.rotation, overlay=settings.layer != 'behind')
