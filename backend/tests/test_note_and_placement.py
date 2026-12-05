import unicodedata
from io import BytesIO

import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageDraw
from pydantic import ValidationError

from common.contracts import NoteSettings, WatermarkSettings
from common.image_layers import watermark_image_layers
from common.pdf import add_watermark
from common.pdf_layers import watermark_pdf_layers
from test_image_templates import asset
from test_pdf import sample_pdf

VIETNAMESE = 'Tài liệu này không được phép sao chép'


def spans(page, text):
    return [pymupdf.Rect(span['bbox']) for block in page.get_text('dict')['blocks'] if 'lines' in block
            for line in block['lines'] for span in line['spans'] if text in span['text']]


def test_vietnamese_and_english_text_is_drawn_exactly_as_typed():
    decomposed = unicodedata.normalize('NFD', 'BẢN NHÁP')
    settings = WatermarkSettings(text=decomposed, rotation=0)
    assert settings.text == 'BẢN NHÁP'                         # Stored composed, as it is displayed.
    result = add_watermark(sample_pdf(), settings)
    with pymupdf.open(stream=result) as pdf:
        assert 'BẢN NHÁP' in pdf[0].get_text()
        assert any('Noto Sans' in font[3] for font in pdf[0].get_fonts())


@pytest.mark.parametrize('text', ['DRAFT\nCOPY', 'TAB\tHERE', '中文', '   '])
def test_text_the_font_cannot_draw_on_one_line_is_rejected(text):
    with pytest.raises(ValidationError):
        WatermarkSettings(text=text)
    with pytest.raises(ValidationError):
        NoteSettings(text=text)


@pytest.mark.parametrize('position', ['top_left', 'top_right', 'bottom_left', 'bottom_right'])
def test_corner_positions_touch_the_page_margins(position):
    result = add_watermark(sample_pdf(), WatermarkSettings(text='CORNER', position=position, rotation=0, font_size=24))
    with pymupdf.open(stream=result) as pdf:
        for page in pdf:
            rect = page.search_for('CORNER')[0]
            if 'left' in position:
                assert rect.x0 == pytest.approx(24, abs=1)
            else:
                assert rect.x1 == pytest.approx(page.rect.width - 24, abs=1)
            if 'top' in position:
                assert rect.y0 == pytest.approx(24, abs=1.5)
            else:
                assert rect.y1 == pytest.approx(page.rect.height - 24, abs=1.5)


@pytest.mark.parametrize('position', ['top_left', 'bottom_right', 'custom'])
@pytest.mark.parametrize('rotation', [0, 35, 90])
def test_a_large_rotated_watermark_never_crosses_the_page_margin(position, rotation):
    settings = WatermarkSettings(text='A VERY LONG WATERMARK TEXT', font_size=120, rotation=rotation,
                                 position=position, position_x=100, position_y=0)
    result = add_watermark(sample_pdf(), settings)
    with pymupdf.open(stream=result) as pdf:
        for page in pdf:
            # Rotated spans report an unrotated box, so check the drawn ink:
            # nothing but white paper within the 24 pt margin.
            assert spans(page, 'A VERY LONG')
            pix = page.get_pixmap()
            image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
            inner = page.rect + (23, 23, -23, -23)
            outside = [(x, y) for x in range(pix.width) for y in range(pix.height)
                       if not inner.contains(pymupdf.Point(x + .5, y + .5)) and image.getpixel((x, y)) != (255, 255, 255)]
            assert not outside


@pytest.mark.parametrize('position', ['top', 'bottom'])
@pytest.mark.parametrize('align', ['left', 'center', 'right'])
def test_note_sits_on_its_margin_and_alignment(position, align):
    settings = WatermarkSettings(text='DRAFT', note=NoteSettings(text=VIETNAMESE, position=position, align=align))
    result = add_watermark(sample_pdf(), settings)
    with pymupdf.open(stream=result) as pdf:
        page = pdf[0]
        rect = page.search_for(VIETNAMESE)[0]
        assert page.rect.contains(rect)
        if position == 'top':
            assert rect.y0 == pytest.approx(24, abs=2.5)
        else:
            assert rect.y1 == pytest.approx(page.rect.height - 24, abs=1)
        if align == 'left':
            assert rect.x0 == pytest.approx(24, abs=1)
        elif align == 'right':
            assert rect.x1 == pytest.approx(page.rect.width - 24, abs=1)
        else:
            assert (rect.x0 + rect.x1) / 2 == pytest.approx(page.rect.width / 2, abs=1)


def test_a_long_note_shrinks_to_fit_between_the_margins():
    text = 'This document is confidential and may not be copied or shared without permission'
    settings = WatermarkSettings(note=NoteSettings(text=text, font_size=24))
    with pymupdf.open(stream=add_watermark(sample_pdf(), settings)) as pdf:
        page = pdf[0]
        rect = spans(page, 'confidential')[0]
        assert rect.x0 >= 23.5 and rect.x1 <= page.rect.width - 23.5


def test_note_follows_the_page_selection_in_the_layered_pdf_export():
    settings = WatermarkSettings(text='DRAFT', note=NoteSettings(text=VIETNAMESE), page_scope='selected', pages=[2])
    result = watermark_pdf_layers(sample_pdf(), settings)
    with pymupdf.open(stream=result) as pdf:
        assert [VIETNAMESE in page.get_text() for page in pdf] == [number == 2 for number in range(1, pdf.page_count + 1)]


def test_note_appears_with_an_image_watermark_on_an_uploaded_image():
    image = Image.new('RGB', (800, 1100), 'white')
    ImageDraw.Draw(image).text((60, 80), 'Body text', fill='black')
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    settings = WatermarkSettings(kind='image', image_document_id='00000000-0000-0000-0000-000000000001',
                                 layer='under_image', opacity=1, note=NoteSettings(text=VIETNAMESE, position='top'))
    settings._asset_bytes = asset()
    with pymupdf.open(stream=watermark_image_layers(buffer.getvalue(), settings)) as pdf:
        assert VIETNAMESE in pdf[0].get_text()


def test_settings_saved_before_notes_existed_still_validate():
    legacy = WatermarkSettings.model_validate({'text': 'DRAFT', 'position': 'bottom', 'schema_version': 2})
    assert legacy.note is None
    assert WatermarkSettings.model_validate({**legacy.model_dump(), 'schema_version': 3,
                                             'note': {'text': 'Do not copy'}}).note.position == 'bottom'


def note_pixels(pdf_bytes, band):
    """Rendered pixels of the first page inside `band` (a PDF-space rect)."""
    with pymupdf.open(stream=pdf_bytes) as pdf:
        page = pdf[0]
        pix = page.get_pixmap(clip=band)
        assert any('Italic' in font[3] for font in page.get_fonts())  # The note uses the italic face.
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3]


def test_note_is_printed_above_native_pdf_content():
    with pymupdf.open() as source:
        page = source.new_page(width=595, height=842)
        page.draw_rect(pymupdf.Rect(0, 760, 595, 842), color=(0, 0, 0), fill=(0, 0, 0))   # Dark footer band.
        page.insert_text((60, 100), 'Body text')
        data = source.tobytes()
    settings = WatermarkSettings(text='DRAFT', note=NoteSettings(text=VIETNAMESE, color='#ffffff', opacity=1, font_size=14))
    pixels = note_pixels(watermark_pdf_layers(data, settings), pymupdf.Rect(0, 790, 595, 820))
    assert (pixels.min(axis=2) > 200).sum() > 50                   # White note glyphs on the black band.


def test_note_is_printed_above_the_foreground_of_an_uploaded_image():
    image = Image.new('RGB', (800, 1100), 'white')
    draw = ImageDraw.Draw(image)
    draw.text((60, 80), 'Body text', fill='black')
    draw.rectangle((0, 960, 800, 1100), fill='black')                # Dark band where the note goes.
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    settings = WatermarkSettings(layer='under_image', text='DRAFT', note=NoteSettings(text=VIETNAMESE, color='#ffffff', opacity=1, font_size=14))
    with pymupdf.open(stream=watermark_image_layers(buffer.getvalue(), settings)) as pdf:
        height = pdf[0].rect.height
        band = pymupdf.Rect(0, height - 45, pdf[0].rect.width, height - 20)
    pixels = note_pixels(watermark_image_layers(buffer.getvalue(), settings), band)
    assert (pixels.min(axis=2) > 200).sum() > 50
