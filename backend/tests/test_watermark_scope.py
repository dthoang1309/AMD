import pymupdf
import pytest
from io import BytesIO
from PIL import Image
from pydantic import ValidationError

from common.contracts import WatermarkSettings
from common.pdf import UnsupportedDocument, add_watermark, inspect_image, source_to_pdf, preview_pages
from test_pdf import sample_pdf


@pytest.mark.parametrize('scope,pages', [('current', [2]), ('selected', [1, 3]), ('all', [])])
def test_only_requested_pages_are_modified(scope, pages):
    source = sample_pdf()
    output = add_watermark(source, WatermarkSettings(text='ONLY HERE', page_scope=scope, pages=pages))
    with pymupdf.open(stream=source) as original, pymupdf.open(stream=output) as result:
        for number, (before, after) in enumerate(zip(original, result), 1):
            assert ('ONLY HERE' in after.get_text()) == (scope == 'all' or number in pages)
            assert before.rect == after.rect
            if scope != 'all' and number not in pages:
                assert before.get_pixmap().samples == after.get_pixmap().samples
                assert before.rotation == after.rotation


@pytest.mark.parametrize('position', ['left', 'right', 'top', 'bottom', 'center'])
def test_positions_fit_visible_page(position):
    result = add_watermark(sample_pdf(), WatermarkSettings(text='MARK', position=position, rotation=0, font_size=24))
    with pymupdf.open(stream=result) as pdf:
        for page in pdf:
            rect = page.search_for('MARK')[0]
            assert page.rect.contains(rect)
            if position == 'left': assert rect.x0 == pytest.approx(24, abs=1)
            if position == 'right': assert rect.x1 == pytest.approx(page.rect.width - 24, abs=1)
            if position == 'top': assert rect.y0 == pytest.approx(24, abs=1)
            if position == 'bottom': assert rect.y1 == pytest.approx(page.rect.height - 24, abs=1)


def test_behind_content_is_under_existing_opaque_background():
    with pymupdf.open() as source:
        page = source.new_page()
        page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
        page.insert_text((50, 70), 'Original text stays in front')
        data = source.tobytes()
        original_pixels = page.get_pixmap().samples
    behind = add_watermark(data, WatermarkSettings(text='BACKGROUND', opacity=1, layer='behind'))
    front = add_watermark(data, WatermarkSettings(text='BACKGROUND', opacity=1, layer='front'))
    with pymupdf.open(stream=behind) as pdf:
        assert pdf[0].get_pixmap().samples == original_pixels
        assert 'BACKGROUND' in pdf[0].get_text()
        assert pdf[0].get_bboxlog()[0][0] == 'fill-text'
    with pymupdf.open(stream=front) as pdf:
        assert pdf[0].get_pixmap().samples != original_pixels


def test_zero_opacity_keeps_original_visuals():
    source = sample_pdf()
    result = add_watermark(source, WatermarkSettings(opacity=0))
    with pymupdf.open(stream=source) as before, pymupdf.open(stream=result) as after:
        assert all(a.get_pixmap().samples == b.get_pixmap().samples for a, b in zip(before, after))


@pytest.mark.parametrize('kind', ['png', 'jpeg'])
def test_image_is_converted_to_single_page_pdf(kind):
    with pymupdf.open() as source:
        page = source.new_page(width=320, height=200)
        page.draw_rect(page.rect, fill=(.2, .5, .8))
        image = page.get_pixmap().tobytes(kind)
    assert inspect_image(image)['ext'] == kind
    pdf = source_to_pdf(image)
    marked = add_watermark(pdf, WatermarkSettings(text='IMAGE PDF', position='right'))
    with pymupdf.open(stream=marked) as result:
        assert len(result) == 1
        assert 'IMAGE PDF' in result[0].get_text()
        assert result[0].rect.width / result[0].rect.height == pytest.approx(1.6)
        assert result[0].get_images()
    assert list(preview_pages(image))[0][1].startswith(b'\x89PNG')


@pytest.mark.parametrize('settings', [dict(page_scope='selected'), dict(page_scope='current', pages=[1, 2]), dict(page_scope='all', pages=[1]), dict(page_scope='selected', pages=[0]), dict(page_scope='selected', pages=[1, 1])])
def test_invalid_selections_rejected(settings):
    with pytest.raises(ValidationError):
        WatermarkSettings(**settings)


def test_out_of_range_page_and_invalid_image_rejected():
    with pytest.raises(UnsupportedDocument, match='page'):
        add_watermark(sample_pdf(), WatermarkSettings(page_scope='current', pages=[5]))
    with pytest.raises(UnsupportedDocument):
        source_to_pdf(b'fake image')


def test_image_exif_orientation_is_applied():
    image = Image.new('RGB', (320, 200), 'blue')
    exif = Image.Exif()
    exif[274] = 6
    data = BytesIO()
    image.save(data, format='JPEG', exif=exif)
    with pymupdf.open(stream=source_to_pdf(data.getvalue())) as result:
        assert result[0].rect.width / result[0].rect.height == pytest.approx(200 / 320)


def test_oversized_and_animated_images_are_rejected():
    data = BytesIO()
    Image.new('RGB', (12001, 1)).save(data, format='PNG')
    with pytest.raises(UnsupportedDocument, match='12,000'):
        inspect_image(data.getvalue())
    data = BytesIO()
    Image.new('RGB', (10, 10), 'red').save(data, format='PNG', save_all=True, append_images=[Image.new('RGB', (10, 10), 'blue')], duration=100)
    with pytest.raises(UnsupportedDocument, match='single-frame'):
        inspect_image(data.getvalue())

@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_custom_position_uses_visible_page_coordinates(rotation):
    with pymupdf.open() as source:
        page = source.new_page(width=600, height=800)
        page.set_rotation(rotation)
        data = source.tobytes()
    result = add_watermark(data, WatermarkSettings(text='MOVE', font_size=20, rotation=0, position='custom', position_x=30, position_y=65))
    with pymupdf.open(stream=result) as output:
        page = output[0]
        rect = page.search_for('MOVE')[0]
        assert (rect.x0 + rect.x1) / 2 == pytest.approx(page.rect.width * .3, abs=.1)
        assert (rect.y0 + rect.y1) / 2 == pytest.approx(page.rect.height * .65, abs=.1)


@pytest.mark.parametrize('x,y', [(0,0), (100,100), (0,100), (100,0)])
def test_custom_position_clamps_rotated_text_inside_page(x, y):
    result = add_watermark(sample_pdf(), WatermarkSettings(text='MOVABLE WATERMARK', rotation=45, position='custom', position_x=x, position_y=y))
    with pymupdf.open(stream=result) as output:
        for page in output:
            rect = page.search_for('MOVABLE WATERMARK')[0]
            assert rect.x0 >= 23.9 and rect.y0 >= 23.9
            assert rect.x1 <= page.rect.width - 23.9
            assert rect.y1 <= page.rect.height - 23.9


@pytest.mark.parametrize('value', [-1, 101, float('nan'), float('inf')])
def test_custom_position_rejects_invalid_coordinates(value):
    with pytest.raises(ValidationError):
        WatermarkSettings(position='custom', position_x=value)
