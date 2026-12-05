"""Protected foreground layers for flat-background document images."""
from io import BytesIO

import numpy as np
import pymupdf
from PIL import Image, ImageOps

from common.layout import analyze
from common.pdf import inspect_image, source_to_pdf, add_notes, add_watermark


def normalized_image(source):
    inspect_image(source)
    with Image.open(BytesIO(source)) as image:
        return ImageOps.exif_transpose(image).convert('RGBA')


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def raster_layers(image):
    """Split a document raster into (foreground, backing, layout).

    The foreground holds protected content (text, tables, figures, panels):
    interiors keep their original pixels, and anti-aliased edges are matted to
    a soft alpha with the paper removed from their colour, so no pale halo
    surrounds letters on top of the watermark. The backing is plain paper
    under every protected pixel; it goes beneath the watermark so that a soft
    edge is not darkened by the original ink lying underneath it.
    """
    layout = analyze(image)
    foreground = Image.fromarray(np.dstack([layout.colour, layout.alpha]), 'RGBA')
    backing = Image.fromarray(np.dstack([layout.backing, np.where(layout.alpha > 0, 255, 0).astype(np.uint8)]), 'RGBA')
    return foreground, backing, layout


def raster_foreground(image):
    foreground, _, layout = raster_layers(image)
    return foreground, layout


def insert_layer(page, layer, overlay=True):
    # Keep RGB values in transparent pixels. Importing an RGBA PNG directly can
    # zero those colours, creating dark interpolation fringes in PDF viewers.
    page.insert_image(page.rect, stream=png_bytes(layer.convert('RGB')),
                      mask=png_bytes(layer.getchannel('A')), overlay=overlay)


def analyze_image(source):
    foreground, layout = raster_foreground(normalized_image(source))
    return png_bytes(foreground), layout.as_dict()


def foreground_image(source):
    return analyze_image(source)[0]


def watermark_image_layers(source, settings):
    """Original image, paper backing, watermark, the matted foreground, then the note line."""
    foreground, backing, _ = raster_layers(normalized_image(source))
    with pymupdf.open(stream=source_to_pdf(source)) as document:
        insert_layer(document[0], backing)
        base = document.tobytes()
    # add_watermark draws above the page content; the foreground goes on top.
    result = add_watermark(base, settings.model_copy(update={'note': None}))
    with pymupdf.open(stream=result) as document:
        insert_layer(document[0], foreground)
        layered = document.tobytes(garbage=3, deflate=True)
    return add_notes(layered, settings)
