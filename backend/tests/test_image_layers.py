from io import BytesIO
import numpy as np
import pytest
import pymupdf
from PIL import Image, ImageDraw, ImageFont
from common.image_layers import foreground_image, watermark_image_layers
from common.contracts import WatermarkSettings


@pytest.mark.parametrize('format',['PNG','JPEG'])
def test_original_ink_and_card_above_whole_watermark(format):
    image=Image.new('RGB',(600,400),'white')
    draw=ImageDraw.Draw(image)
    draw.rectangle((100,100,500,180),fill='#102030')
    draw.text((100,220),'I                 I',font=ImageFont.load_default(size=42),fill='black')
    stream=BytesIO();image.save(stream,format=format);source=stream.getvalue()
    foreground=Image.open(BytesIO(foreground_image(source)))
    assert foreground.getpixel((300,140))[3]==255
    assert foreground.getpixel((250,245))[3]==0  # No broad horizontal white band.
    output=watermark_image_layers(source,WatermarkSettings(layer='under_image',text='WATERMARK',opacity=1,
        color='#ff0000',font_size=120,rotation=35))
    with pymupdf.open(stream=output) as pdf:
        assert 'WATERMARK' in pdf[0].get_text()
        pix=pdf[0].get_pixmap(matrix=pymupdf.Matrix(600/pdf[0].rect.width,600/pdf[0].rect.width))
        pixels=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
        assert max(abs(a-b) for a,b in zip(pixels.getpixel((300,140)),(16,32,48)))<4


@pytest.mark.parametrize('format', ['PNG', 'JPEG'])
def test_thin_scan_border_does_not_replace_paper_background(format):
    image = Image.new('RGB', (658, 845), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 657, 844), outline='#aaaaaa', width=2)
    draw.rectangle((55, 220, 600, 240), fill='#203040')
    draw.text((55, 80), 'Document text', fill='black', font=ImageFont.load_default(size=24))
    stream = BytesIO()
    image.save(stream, format=format)
    foreground = Image.open(BytesIO(foreground_image(stream.getvalue())))
    assert foreground.getpixel((350, 720))[3] == 0
    assert foreground.getpixel((300, 230))[3] == 255
    assert foreground.getpixel((0, 400))[3] == 255


@pytest.mark.parametrize('format', ['PNG', 'JPEG'])
def test_export_keeps_rgb_under_transparent_mask_without_dark_fringe(format):
    image = Image.new('RGB', (120, 100), 'white')
    ImageDraw.Draw(image).rectangle((30, 30, 80, 60), fill='black')
    stream = BytesIO()
    image.save(stream, format=format)
    source = stream.getvalue()
    expected = Image.open(BytesIO(source)).convert('RGB')
    output = watermark_image_layers(source, WatermarkSettings(layer='under_image', opacity=0))
    with pymupdf.open(stream=output) as doc:
        masked = [(xref, mask) for xref, mask, *_ in doc[0].get_images() if mask]
        assert len(masked) == 2  # Paper backing below the watermark, matted foreground above.
        for xref, mask in masked:
            rgb = Image.open(BytesIO(doc.extract_image(xref)['image'])).convert('RGB')
            alpha = Image.open(BytesIO(doc.extract_image(mask)['image'])).convert('L')
            assert alpha.getpixel((10, 10)) == 0
            # Transparent pixels keep a paper colour, never black, so resampling
            # in a viewer cannot pull a dark fringe into the edge.
            assert min(rgb.getpixel((10, 10))) >= 250
        foreground_rgb = Image.open(BytesIO(doc.extract_image(masked[-1][0])['image'])).convert('RGB')
        assert max(abs(a - b) for a, b in zip(foreground_rgb.getpixel((55, 45)), expected.getpixel((55, 45)))) <= 3
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(120 / page.rect.width, 100 / page.rect.height))
    rendered = np.asarray(Image.frombytes('RGB', (pix.width, pix.height), pix.samples).resize((120, 100))).astype(int)
    difference = np.abs(rendered - np.asarray(expected).astype(int)).max(axis=2)
    assert difference.mean() < 2 and np.percentile(difference, 99) < 40  # Invisible watermark: original look.
