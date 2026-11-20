"""Approximate foreground pixels for flat-background document images."""
from collections import Counter
from io import BytesIO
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


def foreground_image(source):
    original=normalized_image(source)
    image=Image.new('RGBA',original.size,'white')
    image.alpha_composite(original)
    sample=image.convert('RGB');sample.thumbnail((500,500))
    w,h=sample.size
    # Sample inside the page margin too: screenshots/scans often have a thin
    # gray frame whose color is unrelated to the paper background.
    edge=[]
    for fraction in (0.02, 0.04, 0.06):
        inset=max(1,round(min(w,h)*fraction))
        left,right=min(inset,w-1),max(0,w-1-inset)
        top,bottom=min(inset,h-1),max(0,h-1-inset)
        edge += [sample.getpixel((x,y)) for x in range(left,right+1) for y in (top,bottom)]
        edge += [sample.getpixel((x,y)) for y in range(top,bottom+1) for x in (left,right)]
    if not edge:
        edge=list(sample.getdata())
    bucket,count=Counter(tuple(v//16 for v in p) for p in edge).most_common(1)[0]
    if count < len(edge)*.5:
        raise UnsupportedDocument('A plain image background could not be separated reliably. Use a document image with a uniform background.')
    pixels=[p for p in edge if tuple(v//16 for v in p)==bucket]
    color=tuple(round(sum(p[i] for p in pixels)/len(pixels)) for i in range(3))
    difference=ImageChops.difference(image.convert('RGB'),Image.new('RGB',image.size,color))
    r,g,b=difference.split()
    # No connected-region removal and no rectangular text/figure cutouts.
    alpha=ImageChops.lighter(ImageChops.lighter(r,g),b).point(lambda v:255 if v>12 else 0)
    alpha=alpha.filter(ImageFilter.MaxFilter(3))
    image.putalpha(alpha)
    return png_bytes(image)


def watermark_image_layers(source,settings):
    foreground=Image.open(BytesIO(foreground_image(source))).convert('RGBA')
    result=add_watermark(source_to_pdf(source),settings.model_copy(update={'layer':'front'}))
    with pymupdf.open(stream=result) as document:
        # Keep original RGB values even in transparent pixels. Importing an RGBA
        # PNG directly can zero those colors, creating dark interpolation fringes
        # around the binary foreground mask in PDF viewers.
        document[0].insert_image(document[0].rect,
            stream=png_bytes(foreground.convert('RGB')),
            mask=png_bytes(foreground.getchannel('A')),overlay=True)
        return document.tobytes(garbage=3,deflate=True)
