from io import BytesIO
import pymupdf
import pytest
from PIL import Image
from common.pdf_layers import watermark_pdf_layers, prepare_pdf_layers
from common.contracts import WatermarkSettings


@pytest.mark.parametrize('rotation',[0,90,180,270])
@pytest.mark.parametrize('opacity',[0,1])
def test_native_layers_keep_whole_watermark_below_objects(rotation,opacity):
    with pymupdf.open() as doc:
        p=doc.new_page(width=600,height=400)
        p.draw_rect(p.rect,color=None,fill=(.95,.97,1))
        p.draw_rect((200,100,400,210),color=None,fill=(.1,.15,.3))
        p.insert_text((80,270),'Text stays above watermark',fontsize=24)
        image=Image.new('RGB',(40,40),'green');buffer=BytesIO();image.save(buffer,format='PNG')
        p.insert_image((400,250,490,340),stream=buffer.getvalue())
        p.set_cropbox(pymupdf.Rect(10,10,590,390))
        p.set_rotation(rotation)
        doc.new_page().insert_text((50,50),'Unselected')
        source=doc.tobytes()
    result=watermark_pdf_layers(source,WatermarkSettings(layer='under_content',text='WATERMARK',font_size=120,
        rotation=35,opacity=opacity,color='#ff0000',page_scope='selected',pages=[1]))
    with pymupdf.open(stream=source) as before,pymupdf.open(stream=result) as after:
        assert before[1].get_pixmap().samples==after[1].get_pixmap().samples
        before[0].remove_rotation()
        for kind,bounds in before[0].get_bboxlog():
            if kind=='fill-image' or (kind=='fill-path' and pymupdf.Rect(bounds).get_area()<before[0].rect.get_area()*.8):
                assert before[0].get_pixmap(clip=bounds).samples==after[0].get_pixmap(clip=bounds).samples
        assert after[0].get_text().count('WATERMARK')==1
        assert after[0].get_text().count('Text stays above watermark')==1
        assert len(after[0].get_images())==1  # Only the original PNG: watermark stays vector.
        if not opacity:
            assert before[0].get_pixmap().samples==after[0].get_pixmap().samples
    preview=Image.open(BytesIO(prepare_pdf_layers(source,1)[0]))
    assert preview.mode=='RGBA'
    assert preview.getpixel((0,0))[3]==0


@pytest.mark.parametrize('clip_width,alpha,expected', [(600, 1, True), (300, 1, False), (600, .5, False)])
def test_slide_background_with_clip_and_explicit_alpha(clip_width, alpha, expected):
    import pikepdf
    from common.pdf_layers import split_background
    with pikepdf.Pdf.new() as pdf:
        page = pdf.add_blank_page(page_size=(600, 400))
        page.Resources = pikepdf.Dictionary(ExtGState=pikepdf.Dictionary(
            Alpha0=pikepdf.Dictionary(CA=alpha, ca=alpha)))
        commands = f"q 0 0 {clip_width} 400 re W n q /Alpha0 gs .95 .97 1 rg 0 0 600 400 re f Q Q"
        page.Contents = pdf.make_stream(commands.encode())
        background, _ = split_background(page)
        assert bool(background) == expected
        buffer = BytesIO()
        pdf.save(buffer)
    if not expected:
        return
    source = buffer.getvalue()
    preview = Image.open(BytesIO(prepare_pdf_layers(source, 1)[0]))
    assert preview.getpixel((100, 100))[3] == 0
    result = watermark_pdf_layers(source, WatermarkSettings(
        layer='under_content', text='VISIBLE', opacity=1, color='#ff0000'))
    with pymupdf.open(stream=result) as doc:
        pix = doc[0].get_pixmap()
        assert any(pix.samples[i] > 180 and pix.samples[i+1] < 100
                   for i in range(0, len(pix.samples), 3))


@pytest.mark.parametrize('rotation', [0, 90])
def test_scan_and_native_pages_use_distinct_layers(rotation):
    from PIL import ImageDraw
    from common.pdf_layers import scan_foreground
    image = Image.new('RGB', (600, 400), 'white')
    ImageDraw.Draw(image).rectangle((200, 100, 400, 200), fill='#102030')
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    with pymupdf.open() as doc:
        page = doc.new_page(width=600, height=400)
        page.insert_image(page.rect, stream=buffer.getvalue())
        page.set_rotation(rotation)
        doc.new_page().insert_text((50, 50), 'Native page')
        doc.new_page().insert_text((50, 50), 'Unselected')
        source = doc.tobytes()
        assert scan_foreground(doc[1]) is None
    preview = Image.open(BytesIO(prepare_pdf_layers(source, 1)[0]))
    assert preview.getchannel('A').getextrema() == (0, 255)
    result = watermark_pdf_layers(source, WatermarkSettings(
        layer='under_content', text='DRAFT', opacity=1, color='#ff0000',
        font_size=100, page_scope='selected', pages=[1, 2]))
    with pymupdf.open(stream=source) as before, pymupdf.open(stream=result) as after:
        assert before[2].get_pixmap().samples == after[2].get_pixmap().samples
        assert 'Native page' in after[1].get_text()
        assert all('DRAFT' in after[i].get_text() for i in (0, 1))
        pix = after[0].get_pixmap()
        rgb = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        assert rgb.getpixel((300, 150) if not rotation else (250, 300)) == (16, 32, 48)
        assert any(r > 180 and g < 100 and b < 100 for r, g, b in rgb.getdata())
