"""Local OCR-assisted preservation of original image text pixels."""
import csv
import os
import subprocess
from io import BytesIO, StringIO

import pymupdf
from PIL import Image, ImageChops, ImageFilter, ImageOps

from common.pdf import UnsupportedDocument, inspect_image, source_to_pdf, add_watermark


def normalized_image(source):
    inspect_image(source)
    with Image.open(BytesIO(source)) as image:
        return ImageOps.exif_transpose(image).convert('RGBA')


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def detect_words(image):
    # Bound OCR work independently of the original image's pixel dimensions.
    scale = min(1, 2400 / max(image.size))
    ocr_image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))))
    try:
        result = subprocess.run(
            ['tesseract', 'stdin', 'stdout', '-l', 'eng+vie', '--psm', '11', 'tsv'],
            input=png_bytes(ocr_image), capture_output=True, timeout=30,
            env={**os.environ, 'OMP_THREAD_LIMIT': '1'},
        )
    except subprocess.TimeoutExpired as error:
        raise UnsupportedDocument('Image text detection timed out. Try a smaller, clearer image.') from error
    except FileNotFoundError as error:
        raise UnsupportedDocument('Image text detection is unavailable. Start the updated processing worker.') from error
    if result.returncode:
        raise UnsupportedDocument('Image text detection failed. Try a clearer upright document image.')
    boxes = []
    confident = False
    for row in csv.DictReader(StringIO(result.stdout.decode('utf-8', errors='replace')), delimiter='\t'):
        if row['level'] != '5' or not row['text'].strip() or float(row['conf']) < 0:
            continue
        confident |= float(row['conf']) >= 40
        x, y, w, h = [int(row[key]) for key in ('left', 'top', 'width', 'height')]
        boxes.append((max(0, int(x / scale) - 3), max(0, int(y / scale) - 3),
                      min(image.width, int((x + w) / scale) + 4), min(image.height, int((y + h) / scale) + 4)))
        if len(boxes) > 5000:
            raise UnsupportedDocument('Too many image text regions. Split the image before uploading.')
    if not confident or not boxes:
        raise UnsupportedDocument('No reliable image text was detected. Use a clear upright English or Vietnamese document image.')
    return boxes


def text_cutout(image, boxes):
    """Preserve detected glyph pixels, not solid rectangular word boxes."""
    flattened = Image.new('RGBA', image.size, 'white')
    flattened.alpha_composite(image)
    gray = flattened.convert('L')
    mask = Image.new('L', image.size)
    area = 0
    for box in boxes:
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            continue
        area += (x1 - x0) * (y1 - y0)
        if area > 32_000_000:
            raise UnsupportedDocument('Image text regions are too complex. Try a smaller document image.')
        crop = gray.crop(box)
        histogram = crop.histogram()
        # The most common luminance approximates each word's local paper color.
        background = max(range(256), key=lambda value: histogram[value])
        ink = crop.point([255 if abs(value - background) > 12 else 0 for value in range(256)])
        ink = ink.filter(ImageFilter.MaxFilter(3))
        mask.paste(ImageChops.lighter(mask.crop(box), ink), box)
    if not mask.getbbox():
        raise UnsupportedDocument('Text could not be separated from the image background. Try a higher-contrast image.')
    flattened.putalpha(mask)
    return flattened


def prepare_image_text(source):
    image = normalized_image(source)
    flattened = Image.new('RGBA', image.size, 'white')
    flattened.alpha_composite(image)
    return png_bytes(text_cutout(image, detect_words(flattened.convert('RGB'))))


def watermark_image(source, settings):
    if any(number != 1 for number in settings.pages):
        raise UnsupportedDocument('An image has only one page.')
    cutout = prepare_image_text(source)
    output = add_watermark(source_to_pdf(source), settings.model_copy(update={'layer': 'front'}))
    with pymupdf.open(stream=output, filetype='pdf') as document:
        # Preserve original image pixels over the watermark using the OCR mask.
        document[0].insert_image(document[0].rect, stream=cutout, overlay=True)
        return document.tobytes(garbage=3, deflate=True)
