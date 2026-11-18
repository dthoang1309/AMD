"""Text protection must keep native glyphs above a continuous watermark."""
import pymupdf
import pytest
from common.contracts import WatermarkSettings
from common.pdf import add_watermark, UnsupportedDocument


def protected_source(rotation=0, crop=False):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=600, height=400)
        page.draw_rect(page.rect, color=None, fill=(.95, .97, 1))
        page.insert_text((150, 200), 'Original text must stay readable', fontsize=18)
        page.insert_text((155, 201), 'Overlapping text', fontsize=12, color=(0, .2, .5))
        if crop:
            page.set_cropbox(pymupdf.Rect(30, 20, 570, 380))
        page.set_rotation(rotation)
        pdf.new_page(width=600, height=400).insert_text((100,100), 'Unselected page')
        return pdf.tobytes()


@pytest.mark.parametrize('opacity', [0, .2, .6, 1])
@pytest.mark.parametrize('rotation,crop', [(0,False),(90,False),(180,True),(270,True)])
def test_protection_preserves_opaque_glyphs(opacity, rotation, crop):
    source = protected_source(rotation, crop)
    result = add_watermark(source, WatermarkSettings(text='WATERMARK', opacity=opacity, font_size=120,
        rotation=45, color='#ff0000', layer='protect_text', page_scope='selected', pages=[1]))
    with pymupdf.open(stream=source) as original, pymupdf.open(stream=result) as output:
        assert original[1].get_pixmap().samples == output[1].get_pixmap().samples
        original[0].remove_rotation()
        before = original[0].get_pixmap(matrix=pymupdf.Matrix(2,2)).samples
        after = output[0].get_pixmap(matrix=pymupdf.Matrix(2,2)).samples
        # Opaque black letter interiors must remain black; spaces may show watermark.
        ink = [i for i in range(0, len(before), 3) if before[i:i+3] == bytes(3)]
        assert len(ink) > 100
        assert all(after[i:i+3] == bytes(3) for i in ink)
        if opacity == 0:
            assert before == after
        text = output[0].get_text()
        assert text.count('Original text must stay readable') == 1
        traces = output[0].get_texttrace()
        assert ''.join(chr(c[0]) for c in traces[0]['chars']) == 'WATERMARK'
        assert 'Original text must stay readable' in output[0].get_text()
        if opacity:
            assert original[0].get_pixmap().samples != output[0].get_pixmap().samples


def test_image_only_and_invisible_ocr_text_are_not_claimed_protected():
    for invisible in (False, True):
        with pymupdf.open() as pdf:
            page=pdf.new_page()
            if invisible:
                page.insert_text((50,50), 'Invisible OCR text', render_mode=3)
            source=pdf.tobytes()
        with pytest.raises(UnsupportedDocument, match='no native text'):
            add_watermark(source, WatermarkSettings(layer='protect_text'))


def test_watermark_is_continuous_between_letters_and_links_survive():
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=400, height=300)
        page.draw_rect(page.rect, color=None, fill=(1,1,1))
        page.insert_text((60,150), 'I                     I', fontsize=45)
        page.insert_link({'kind': pymupdf.LINK_URI, 'from': pymupdf.Rect(50,100,350,160), 'uri': 'https://example.com'})
        source = pdf.tobytes()
    result = add_watermark(source, WatermarkSettings(text='MMMMMMMM', rotation=0, font_size=65, opacity=1, color='#ff0000', layer='protect_text'))
    with pymupdf.open(stream=result) as pdf:
        page = pdf[0]
        assert page.get_links()[0]['uri'] == 'https://example.com'
        pix = page.get_pixmap(clip=pymupdf.Rect(150,120,250,145))
        colors = list(zip(*[iter(pix.samples)]*3))
        assert sum(r > 200 and g < 50 and b < 50 for r,g,b in colors) > 100
        assert not page.get_images()
        assert page.get_text().count('I                     I') == 1
