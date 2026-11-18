from io import BytesIO
from types import SimpleNamespace
import subprocess

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont

from common import image_text
from common.contracts import JobRequest, WatermarkSettings
from common.pdf import UnsupportedDocument, source_to_pdf


def fixture_image():
    image = Image.new('RGB', (600, 300), 'white')
    ImageDraw.Draw(image).text((70, 120), 'READ THIS TEXT', font=ImageFont.load_default(size=38), fill='black')
    return image


def test_cutout_keeps_ink_but_not_rectangular_background():
    image = fixture_image()
    cutout = image_text.text_cutout(image.convert('RGBA'), [(65, 115, 440, 170)])
    original = list(image.get_flattened_data())
    result = list(cutout.get_flattened_data())
    ink = [i for i, pixel in enumerate(original) if pixel == (0, 0, 0)]
    assert len(ink) > 500
    assert all(result[i] == (0, 0, 0, 255) for i in ink)
    assert cutout.getpixel((65,115))[3] == 0
    assert cutout.getpixel((300,100))[3] == 0


@pytest.mark.parametrize('format', ['PNG', 'JPEG'])
@pytest.mark.parametrize('opacity', [0, .2, 1])
def test_image_watermark_preserves_dark_glyphs(monkeypatch, format, opacity):
    monkeypatch.setattr(image_text, 'detect_words', lambda image: [(65,115,440,170)])
    stream = BytesIO()
    fixture_image().save(stream, format=format)
    source = stream.getvalue()
    result = image_text.watermark_image(source, WatermarkSettings(layer='protect_image', text='MMMMMMMM',
        color='#ff0000', font_size=110, rotation=0, opacity=opacity))
    with pymupdf.open(stream=source_to_pdf(source)) as original, pymupdf.open(stream=result) as output:
        scale = 600 / original[0].rect.width
        before = original[0].get_pixmap(matrix=pymupdf.Matrix(scale,scale)).samples
        after = output[0].get_pixmap(matrix=pymupdf.Matrix(scale,scale)).samples
        ink = [i for i in range(0,len(before),3) if before[i:i+3] == bytes(3)]
        assert ink and all(max(after[i:i+3]) <= 2 for i in ink)
        if opacity:
            assert sum(after[i] > 180 and after[i] - after[i+1] > 20 for i in range(0,len(after),3)) > 100
        assert 'MMMMMMMM' in output[0].get_text()


def test_ocr_failure_is_explicit(monkeypatch):
    monkeypatch.setattr(image_text.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0,
        stdout=b'level\tleft\ttop\twidth\theight\tconf\ttext\n'))
    with pytest.raises(UnsupportedDocument, match='No reliable'):
        image_text.detect_words(fixture_image())
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired('tesseract',30)
    monkeypatch.setattr(image_text.subprocess, 'run', timeout)
    with pytest.raises(UnsupportedDocument, match='timed out'):
        image_text.detect_words(fixture_image())


def test_preparation_contract():
    from uuid import uuid4
    body = JobRequest(document_id=uuid4(), request_id=uuid4(), operation='prepare_image', settings={})
    assert body.settings.model_dump() == {}
