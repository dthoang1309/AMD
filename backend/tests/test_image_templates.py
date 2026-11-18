from io import BytesIO
import pymupdf
import pytest
from PIL import Image, ImageDraw
from common.contracts import WatermarkSettings
from common.pdf_layers import watermark_pdf_layers
from common.image_layers import watermark_image_layers


def asset():
    image = Image.new('RGBA', (120, 60))
    ImageDraw.Draw(image).rectangle((10, 10, 110, 50), fill=(255, 0, 0, 255))
    buffer = BytesIO(); image.save(buffer, format='PNG')
    return buffer.getvalue()


@pytest.mark.parametrize('kind', ['image', 'image_text'])
@pytest.mark.parametrize('opacity', [0, 1])
def test_private_image_template_native_pages(kind, opacity):
    with pymupdf.open() as doc:
        page = doc.new_page(width=600, height=400)
        page.insert_text((30, 40), 'Original text')
        doc.new_page().insert_text((40, 40), 'Unselected')
        source = doc.tobytes()
    settings = WatermarkSettings(kind=kind, image_document_id='00000000-0000-0000-0000-000000000001',
        text='MY BRAND', layer='under_content', image_width=160, rotation=25, opacity=opacity,
        page_scope='selected', pages=[1])
    settings._asset_bytes = asset()
    assert '_asset_bytes' not in settings.model_dump()
    result = watermark_pdf_layers(source, settings)
    with pymupdf.open(stream=result) as out, pymupdf.open(stream=source) as before:
        assert 'Original text' in out[0].get_text()
        assert out[1].get_pixmap().samples == before[1].get_pixmap().samples
        if kind == 'image_text':
            assert 'MY BRAND' in out[0].get_text()
            spans = [s for b in out[0].get_text('dict')['blocks'] if 'lines' in b for line in b['lines'] for s in line['spans'] if 'MY BRAND' in s['text']]
            assert spans and spans[0]['size'] > 20
        a, b = out[0].get_pixmap().samples, before[0].get_pixmap().samples
        if opacity == 0:
            assert max(abs(x-y) for x,y in zip(a,b)) <= 2
        else:
            assert sum(abs(x-y)>10 for x,y in zip(a,b)) > 100


def test_image_template_on_uploaded_image():
    image = Image.new('RGB', (600, 400), 'white')
    buffer = BytesIO(); image.save(buffer, format='PNG')
    settings = WatermarkSettings(kind='image', image_document_id='00000000-0000-0000-0000-000000000001',
                                 layer='under_image', opacity=1, rotation=0)
    settings._asset_bytes = asset()
    with pymupdf.open(stream=watermark_image_layers(buffer.getvalue(), settings)) as out:
        pix = out[0].get_pixmap()
        raw = pix.samples
        assert any(raw[i] > 200 and raw[i+1] < 100 for i in range(0,len(raw),3))


def test_image_template_requires_asset():
    with pytest.raises(ValueError): WatermarkSettings(kind='image')
