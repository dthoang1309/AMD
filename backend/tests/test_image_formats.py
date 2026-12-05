from io import BytesIO

import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageDraw
from pillow_heif import register_heif_opener

from common.contracts import WatermarkSettings
from common.image_layers import watermark_image_layers
from common.images import MAX_PIXELS, normalize_image
from common.pdf import UnsupportedDocument, inspect_image
from common.pdf_layers import watermark_pdf_layers

register_heif_opener()


def page(size=(900, 1200), mode='RGB', background='white'):
    image = Image.new(mode, size, background)
    draw = ImageDraw.Draw(image)
    for row in range(8):
        draw.rectangle((80, 120 + row * 110, 820, 150 + row * 110), fill='black' if mode != 'RGBA' else (0, 0, 0, 255))
    return image


def encoded(image, format, **options):
    buffer = BytesIO()
    image.save(buffer, format=format, **options)
    return buffer.getvalue()


def stored_image(stored):
    return Image.open(BytesIO(stored.data))


@pytest.mark.parametrize('format,options,expected', [
    ('WEBP', {'quality': 90}, 'png'),
    ('WEBP', {'lossless': True}, 'png'),
    ('AVIF', {'quality': 80}, 'jpeg'),
    ('HEIF', {'quality': 90}, 'jpeg'),
    ('GIF', {}, 'png'),
    ('BMP', {}, 'png'),
    ('TIFF', {'compression': 'tiff_lzw'}, 'png'),
])
def test_common_image_formats_are_stored_as_png_or_jpeg(format, options, expected):
    original = page()
    stored = normalize_image(encoded(original, format, **options))
    assert (stored.source_type, stored.page_count) == (expected, 1)
    assert inspect_image(stored.data)['ext'] == expected        # The rest of the pipeline accepts it.
    result = stored_image(stored)
    assert result.size == original.size
    # Same picture: dark bars where the original has them.
    gray = np.asarray(result.convert('L')).astype(int)
    assert gray[135, 450] < 60 and gray[190, 450] > 200


def test_png_and_jpeg_within_limits_are_stored_unchanged():
    for format in ('PNG', 'JPEG'):
        data = encoded(page(), format)
        stored = normalize_image(data)
        assert stored.data == data
        assert stored.source_type == format.lower()


def test_transparency_survives_conversion():
    image = Image.new('RGBA', (400, 300), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((100, 50, 300, 250), fill=(200, 30, 40, 255))
    for format in ('WEBP', 'AVIF'):
        stored = normalize_image(encoded(image, format, lossless=True) if format == 'WEBP' else encoded(image, format))
        result = stored_image(stored)
        assert stored.source_type == 'png' and result.mode == 'RGBA'
        assert result.getpixel((5, 5))[3] == 0 and result.getpixel((200, 150))[3] == 255


def test_multi_page_tiff_becomes_a_scanned_pdf_that_can_be_watermarked():
    frames = [page(), page(size=(1200, 900)), page()]
    data = encoded(frames[0], 'TIFF', save_all=True, append_images=frames[1:], compression='tiff_lzw')
    stored = normalize_image(data)
    assert (stored.source_type, stored.page_count) == ('pdf', 3)
    with pymupdf.open(stream=stored.data) as pdf:
        assert pdf.page_count == 3
        assert pdf[1].rect.width > pdf[1].rect.height             # Each page keeps its own shape.
        assert all(page.get_images() and not page.get_text().strip() for page in pdf)
    result = watermark_pdf_layers(stored.data, WatermarkSettings(text='SCAN', opacity=1))
    with pymupdf.open(stream=result) as pdf:
        assert all('SCAN' in page.get_text() for page in pdf)


def test_large_photos_are_scaled_down_instead_of_refused():
    huge = Image.new('RGB', (6000, 4000), 'white')                 # 24 megapixels.
    ImageDraw.Draw(huge).rectangle((500, 500, 5500, 900), fill='black')
    for format in ('JPEG', 'PNG'):
        stored = normalize_image(encoded(huge, format))
        result = stored_image(stored)
        assert result.width * result.height <= MAX_PIXELS
        assert result.width / result.height == pytest.approx(1.5, abs=.01)
        inspect_image(stored.data)


def test_sixteen_bit_and_cmyk_tiffs_become_ordinary_images():
    deep = Image.fromarray((np.linspace(0, 65535, 300 * 200).reshape(200, 300)).astype(np.uint16))
    stored = normalize_image(encoded(deep, 'TIFF'))
    result = np.asarray(stored_image(stored).convert('L')).astype(int)
    assert result[0, 0] < 5 and result[-1, -1] > 250                # Stretched, not clipped to white.
    cmyk = page().convert('CMYK')
    stored = normalize_image(encoded(cmyk, 'TIFF'))
    assert stored_image(stored).mode == 'RGB'


def test_phone_photo_orientation_is_applied():
    image = page(size=(1200, 900))
    exif = Image.Exif()
    exif[274] = 6                                                  # Rotate 90° clockwise when shown.
    stored = normalize_image(encoded(image, 'WEBP', exif=exif.tobytes()))
    assert stored_image(stored).size == (900, 1200)


@pytest.mark.parametrize('data', [
    b'not an image at all',
    b'%PDF-1.7 pretending to be a picture',
])
def test_unreadable_uploads_are_refused(data):
    with pytest.raises(UnsupportedDocument):
        normalize_image(data)


def test_animated_images_are_refused():
    frames = [page(size=(200, 200)), page(size=(200, 200), background='gray')]
    for format in ('GIF', 'WEBP'):
        with pytest.raises(UnsupportedDocument, match='Animated'):
            normalize_image(encoded(frames[0], format, save_all=True, append_images=frames[1:], duration=100))


def test_a_converted_image_watermarks_like_a_png():
    stored = normalize_image(encoded(page(), 'WEBP', quality=90))
    result = watermark_image_layers(stored.data, WatermarkSettings(layer='under_image', text='WEBP INPUT', opacity=1))
    with pymupdf.open(stream=result) as pdf:
        assert 'WEBP INPUT' in pdf[0].get_text()
