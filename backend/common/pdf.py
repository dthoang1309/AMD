import math
from io import BytesIO
import warnings

import pymupdf
from PIL import Image, ImageOps

from common import config
from common.contracts import WatermarkSettings


class UnsupportedDocument(ValueError):
    pass


def open_pdf(data: bytes):
    if not data.startswith(b"%PDF-"):
        raise UnsupportedDocument("Upload a valid PDF document.")
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as error:
        raise UnsupportedDocument("This PDF is damaged or cannot be read.") from error
    if document.needs_pass:
        document.close()
        raise UnsupportedDocument("Password-protected PDFs are not supported.")
    if not 1 <= document.page_count <= config.MAX_PAGES:
        document.close()
        raise UnsupportedDocument(f"Upload a PDF with 1 to {config.MAX_PAGES} pages.")
    if document.is_repaired:
        document.close()
        raise UnsupportedDocument("This PDF requires repair. Export a fresh PDF before uploading.")
    for page in document:
        if max(page.rect.width, page.rect.height) > 3000 or min(page.rect.width, page.rect.height) < 50:
            document.close()
            raise UnsupportedDocument("This PDF uses unsupported page dimensions.")
    return document


def add_watermark(source: bytes, settings: WatermarkSettings) -> bytes:
    """Draw the watermark above each selected page's existing content.

    The layered exporters in pdf_layers and image_layers either draw it on a
    blank page used as an underlay, or composite the original foreground above
    the result.
    """
    with open_pdf(source) as document:
        if any(number > document.page_count for number in settings.pages):
            raise UnsupportedDocument("A selected page does not exist in this document.")
        for index, page in enumerate(document):
            if settings.page_scope != "all" and index + 1 not in settings.pages:
                continue
            # Normalize page rotation while preserving its visual appearance.
            page.remove_rotation()
            if settings.kind != 'text':
                from common.image_stamp import insert_image_stamp
                insert_image_stamp(page, settings)
                continue
            rect = page.rect
            margin = 24
            font = pymupdf.Font("helv")
            width = font.text_length(settings.text, fontsize=settings.font_size)
            height = settings.font_size * (font.ascender - font.descender)
            angle = math.radians(settings.rotation)
            box_width = abs(width * math.cos(angle)) + abs(height * math.sin(angle))
            box_height = abs(width * math.sin(angle)) + abs(height * math.cos(angle))
            scale = min(1, (rect.width - margin * 2) / max(box_width, 1), (rect.height - margin * 2) / max(box_height, 1))
            size = settings.font_size * scale
            width = font.text_length(settings.text, fontsize=size)
            box_height *= scale
            box_width *= scale
            cx = rect.width / 2
            cy = rect.height / 2
            if settings.position == "top":
                cy = margin + box_height / 2
            elif settings.position == "bottom":
                cy = rect.height - margin - box_height / 2
            if settings.position == "left":
                cx = margin + box_width / 2
            elif settings.position == "right":
                cx = rect.width - margin - box_width / 2
            if settings.position == "custom":
                cx = max(margin + box_width / 2, min(rect.width - margin - box_width / 2, rect.width * settings.position_x / 100))
                cy = max(margin + box_height / 2, min(rect.height - margin - box_height / 2, rect.height * settings.position_y / 100))
            center = pymupdf.Point(cx, cy)
            baseline = pymupdf.Point(center.x - width / 2, center.y + size * (font.ascender + font.descender) / 2)
            color = tuple(int(settings.color[index:index + 2], 16) / 255 for index in (1, 3, 5))
            page.insert_text(
                baseline, settings.text, fontname="helv", fontsize=size, color=color,
                fill_opacity=settings.opacity, stroke_opacity=settings.opacity,
                morph=(center, pymupdf.Matrix(settings.rotation)),
            )
        return document.tobytes(garbage=3, deflate=True)


def preview_pages(data: bytes):
    with open_pdf(source_to_pdf(data)) as document:
        for index, page in enumerate(document):
            scale = min(1.25, 1100 / max(page.rect.width, page.rect.height))
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            yield index, pixmap.tobytes("png")


def inspect_image(data: bytes):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format not in ('PNG', 'JPEG') or getattr(image, 'n_frames', 1) != 1:
                    raise UnsupportedDocument("Upload a single-frame PNG or JPEG image.")
                width, height = image.size
                if min(width, height) < 1 or max(width, height) > 12000 or width * height > 16_000_000:
                    raise UnsupportedDocument("Images must be at most 16 megapixels and 12,000 pixels per side.")
                profile = {'width': width, 'height': height, 'ext': image.format.lower()}
                image.verify()
                return profile
    except UnsupportedDocument:
        raise
    except Exception as error:
        raise UnsupportedDocument("Upload a readable PNG or JPEG image.") from error


def source_to_pdf(data: bytes) -> bytes:
    if data.startswith(b"%PDF-"):
        return data
    profile = inspect_image(data)
    try:
        with Image.open(BytesIO(data)) as original:
            if original.getexif().get(274, 1) != 1:
                corrected = ImageOps.exif_transpose(original)
                buffer = BytesIO()
                corrected.save(buffer, format='PNG')
                data, profile['ext'] = buffer.getvalue(), 'png'
        with pymupdf.open(stream=data, filetype=profile["ext"]) as image:
            converted = image.convert_to_pdf()
        with pymupdf.open(stream=converted, filetype="pdf") as source, pymupdf.open() as output:
            rect = source[0].rect
            scale = min(595 / rect.width, 842 / rect.height) if rect.height >= rect.width else min(842 / rect.width, 595 / rect.height)
            page = output.new_page(width=max(50, rect.width * scale), height=max(50, rect.height * scale))
            page.show_pdf_page(page.rect, source, 0, keep_proportion=True)
            return output.tobytes(garbage=3, deflate=True)
    except Exception as error:
        raise UnsupportedDocument("This image cannot be converted. Export a fresh PNG or JPEG and try again.") from error
