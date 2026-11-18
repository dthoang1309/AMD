import math
import hashlib
import re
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


def separate_text_layer(page):
    """Split native text from artwork without replacing embedded fonts."""
    if not any(span['type'] in (0, 1) and span['opacity'] > 0 for span in page.get_texttrace()):
        raise UnsupportedDocument(
            f"Page {page.number + 1} has no native text to protect. "
            "Text inside images or scans cannot be separated. Choose another layer order."
        )
    if any(annotation.type[0] == pymupdf.PDF_ANNOT_REDACT for annotation in page.annots()):
        raise UnsupportedDocument("Apply or remove existing redaction annotations before separating text.")
    text_pdf = pymupdf.open()
    try:
        text_pdf.insert_pdf(page.parent, from_page=page.number, to_page=page.number, links=False, annots=False)
        text_page = text_pdf[0]
        text_page.add_redact_annot(text_page.rect, fill=False, cross_out=False)
        text_page.apply_redactions(images=1, graphics=2, text=1)
        # Redaction removes overlapping links, so restore those on the output page.
        links = page.get_links()
        page.add_redact_annot(page.rect, fill=False, cross_out=False)
        page.apply_redactions(images=0, graphics=0, text=0)
        for link in links:
            page.insert_link(link)
        return text_pdf
    except Exception:
        text_pdf.close()
        raise


def add_watermark(source: bytes, settings: WatermarkSettings) -> bytes:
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
            text_layer = separate_text_layer(page) if settings.layer == "protect_text" else None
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
                morph=(center, pymupdf.Matrix(settings.rotation)), overlay=settings.layer != "behind",
            )
            if text_layer is not None:
                try:
                    page.show_pdf_page(page.rect, text_layer, 0, overlay=True)
                finally:
                    text_layer.close()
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


# Accept only a complete, isolated Helvetica text stream. No redaction, image,
# form, clipping, or additional text operators can enter this grammar.
_NUMBER = rb"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?"
_VECTOR = lambda count: rb"\s+".join([_NUMBER] * count)
_TEXT_STREAM = re.compile(
    rb"\s*q\s+/(?P<state>fitzca\d+)\s+gs\s+BT\s+"
    rb"(?:" + _VECTOR(6) + rb"\s+cm\s+)?"
    + _VECTOR(6) + rb"\s+Tm\s+/helv\s+(?P<size>" + _NUMBER + rb")\s+Tf\s+"
    + _VECTOR(3) + rb"\s+RG\s+" + _VECTOR(3) + rb"\s+rg\s+"
    rb"\[<(?P<text>(?:[0-9a-fA-F]{2}){1,60})>\]\s*TJ\s+ET\s+Q\s*"
)


def _candidates(document):
    found = {}
    for index, page in enumerate(document):
        for xref in page.get_contents():
            stream = document.xref_stream(xref)
            match = _TEXT_STREAM.fullmatch(stream)
            if not match:
                continue
            text = bytes.fromhex(match['text'].decode()).decode('ascii', errors='replace')
            if not text.strip() or any(ord(char) < 32 or ord(char) > 126 for char in text):
                continue
            identifier = hashlib.sha256(stream).hexdigest()
            item = found.setdefault(identifier, {"id": identifier, "text": text, "pages": [], "objects": []})
            if index + 1 not in item["pages"]:
                item["pages"].append(index + 1)
            item["objects"].append((index, xref))
            if len(found) > 500:
                raise UnsupportedDocument("Too many text candidates. Please split this PDF before scanning.")
    return found


def analyze_watermarks(source: bytes):
    with open_pdf(source) as document:
        return [{key: item[key] for key in ("id", "text", "pages")} for item in _candidates(document).values()]


def remove_watermarks(source: bytes, candidate_ids: list[str]) -> bytes:
    with open_pdf(source) as document:
        candidates = _candidates(document)
        if not candidate_ids or any(identifier not in candidates for identifier in candidate_ids):
            raise UnsupportedDocument("Selected watermarks are unavailable or unsupported. Scan the document again.")
        removals = {}
        for identifier in candidate_ids:
            for page_number, xref in candidates[identifier]["objects"]:
                removals.setdefault(page_number, set()).add(xref)
        for page_number, selected in removals.items():
            page = document[page_number]
            retained = [xref for xref in page.get_contents() if xref not in selected]
            document.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{xref} 0 R" for xref in retained) + "]")
        return document.tobytes(garbage=3, deflate=True)
