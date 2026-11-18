from io import BytesIO
import pymupdf
import pytest
from PIL import Image, ImageDraw

from common.background import background_mask, prepare_background, watermark_background
from common.contracts import WatermarkSettings


def source_pdf(rotation=0):
    with pymupdf.open() as doc:
        page=doc.new_page(width=600,height=400)
        page.draw_rect(page.rect,fill=(.97,.98,1),color=None)
        page.draw_rect((100,140,500,240),fill=(.05,.1,.2),color=None)
        page.insert_text((120,190),'PROTECTED CONTENT',fontsize=24,color=(1,1,1))
        # White interior must remain protected as part of the framed figure.
        page.draw_rect((50,270,180,350),fill=(1,1,1),color=(0,0,0))
        page.set_rotation(rotation)
        doc.new_page(width=600,height=400).insert_text((50,80),'Unselected page')
        return doc.tobytes()


@pytest.mark.parametrize('rotation',[0,90,180,270])
def test_pdf_shapes_stay_unchanged_and_text_native(rotation):
    source=source_pdf(rotation)
    output=watermark_background(source,WatermarkSettings(layer='protect_background',text='WATERMARK',
        opacity=1,color='#ff0000',font_size=120,rotation=35,page_scope='selected',pages=[1]))
    with pymupdf.open(stream=source) as before, pymupdf.open(stream=output) as after:
        assert before[1].get_pixmap().samples==after[1].get_pixmap().samples
        before[0].remove_rotation()
        for drawing in before[0].get_drawings():
            if drawing['rect'].get_area()<before[0].rect.get_area()*.9:
                assert before[0].get_pixmap(clip=drawing['rect']).samples==after[0].get_pixmap(clip=drawing['rect']).samples
        assert after[0].get_text().count('PROTECTED CONTENT')==1
        assert before[0].get_pixmap().samples!=after[0].get_pixmap().samples


@pytest.mark.parametrize('format',['PNG','JPEG'])
def test_raster_card_and_frame_protected(format):
    image=Image.new('RGB',(600,400),'white')
    draw=ImageDraw.Draw(image)
    draw.rectangle((100,140,500,240),fill='#102040')
    draw.rectangle((50,270,180,350),outline='black',width=3)
    stream=BytesIO();image.save(stream,format=format)
    mask=Image.open(BytesIO(prepare_background(stream.getvalue(),1))).getchannel('A')
    sx,sy=mask.width/600,mask.height/400
    assert mask.getpixel((int(300*sx),int(190*sy)))==0
    assert mask.getpixel((int(110*sx),int(310*sy)))==0
    assert mask.getpixel((int(300*sx),int(80*sy)))==255
    result=watermark_background(stream.getvalue(),WatermarkSettings(layer='protect_background',opacity=1))
    assert result.startswith(b'%PDF-')


def test_blank_paper_is_valid_background():
    mask=background_mask(Image.new('RGB',(200,100),'white'))
    assert mask.getpixel((100,50))==255
