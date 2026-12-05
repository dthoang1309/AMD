"""Turn any supported image upload into what the watermark pipeline works with.

PNG and JPEG uploads are stored as they are. Every other format (WebP, AVIF,
HEIC/HEIF, GIF, BMP, TIFF) is decoded once, on upload, and stored as PNG or
JPEG, so browsers can preview it and the rest of the pipeline keeps working
with two raster formats. A multi-page TIFF becomes a PDF with one scanned page
per image, which then follows the scanned-PDF path. Images over 16 megapixels
or 12,000 pixels per side are scaled down to fit instead of being refused.
"""
from dataclasses import dataclass
from io import BytesIO
import warnings

import numpy as np
import pymupdf
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from common import config
from common.pdf import UnsupportedDocument, inspect_image

register_heif_opener()  # Lets Pillow read HEIC/HEIF photos from phones.

# File extensions offered to users, and the decoders allowed to read them.
IMAGE_SUFFIXES = ('png', 'jpg', 'jpeg', 'jpe', 'jfif', 'webp', 'avif', 'heic', 'heif', 'gif', 'bmp', 'dib', 'tif', 'tiff')
FORMATS = {'PNG', 'JPEG', 'MPO', 'WEBP', 'AVIF', 'HEIF', 'GIF', 'BMP', 'DIB', 'TIFF'}
PHOTO_FORMATS = {'JPEG', 'MPO', 'HEIF', 'AVIF'}   # Stored as JPEG unless transparent.
MAX_PIXELS = 16_000_000
MAX_SIDE = 12_000
MAX_DECODE_PIXELS = 100_000_000                  # Refuse to decode anything larger.
SUPPORTED_MESSAGE = 'Upload a PDF or an image: PNG, JPEG, WebP, AVIF, HEIC, GIF, BMP or TIFF.'


@dataclass(frozen=True)
class StoredUpload:
    data: bytes
    source_type: str    # 'png', 'jpeg' or 'pdf'
    page_count: int


def normalize_image(data: bytes) -> StoredUpload:
    """Validate an image upload and return the bytes to store."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format not in FORMATS:
                    raise UnsupportedDocument(SUPPORTED_MESSAGE)
                width, height = image.size
                if min(width, height) < 1 or width * height > MAX_DECODE_PIXELS:
                    raise UnsupportedDocument('This image is too large to open. Use one under 100 megapixels.')
                frames = getattr(image, 'n_frames', 1)
                if image.format == 'TIFF' and frames > 1:
                    return StoredUpload(frames_to_pdf(image, frames), 'pdf', frames)
                if frames > 1 and image.format not in ('HEIF', 'MPO'):
                    # HEIF and MPO files may hold extra images (depth, live photo); the first is the photo.
                    raise UnsupportedDocument('Animated images are not supported. Save one frame as PNG or JPEG.')
                if image.format in ('PNG', 'JPEG'):
                    try:
                        profile = inspect_image(data)
                        return StoredUpload(data, profile['ext'], 1)
                    except UnsupportedDocument:
                        pass  # Too large or unusual: re-encode below.
                image.load()
                return encode(fit(upright(image)), image.format)
    except UnsupportedDocument:
        raise
    except Exception as error:
        raise UnsupportedDocument(f'This image could not be read. {SUPPORTED_MESSAGE}') from error


def upright(image: Image.Image) -> Image.Image:
    """Apply EXIF orientation and reduce to L, RGB or RGBA."""
    image = ImageOps.exif_transpose(image)
    if image.mode.startswith('I') or image.mode == 'F':
        # 16-bit and float scans: stretch to 8 bits rather than clipping.
        values = np.asarray(image, dtype=np.float64)
        top = values.max() or 1
        return Image.fromarray(np.clip(values / top * 255, 0, 255).astype(np.uint8), 'L')
    if image.mode in ('RGBA', 'RGB', 'L'):
        return image
    transparent = image.mode in ('LA', 'PA', 'RGBa', 'La') or 'transparency' in image.info
    return image.convert('RGBA' if transparent else 'RGB')


def fit(image: Image.Image) -> Image.Image:
    """Scale down to at most MAX_PIXELS and MAX_SIDE, keeping the shape."""
    width, height = image.size
    scale = min(1, (MAX_PIXELS / (width * height)) ** .5, MAX_SIDE / max(width, height))
    if scale >= 1:
        return image
    return image.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.LANCZOS)


def encode(image: Image.Image, source_format: str) -> StoredUpload:
    """Photos without transparency become JPEG (quality 95); everything else lossless PNG."""
    buffer = BytesIO()
    if source_format in PHOTO_FORMATS and image.mode != 'RGBA':
        image.save(buffer, format='JPEG', quality=95, subsampling=0)
        return StoredUpload(buffer.getvalue(), 'jpeg', 1)
    image.save(buffer, format='PNG', optimize=False, compress_level=6)
    return StoredUpload(buffer.getvalue(), 'png', 1)


def frames_to_pdf(image: Image.Image, frames: int) -> bytes:
    """A multi-page TIFF becomes a PDF of image pages, sized like single images (A4 fit)."""
    if frames > config.MAX_PAGES:
        raise UnsupportedDocument(f'Upload a TIFF with at most {config.MAX_PAGES} pages.')
    with pymupdf.open() as output:
        for index in range(frames):
            image.seek(index)
            page_image = fit(upright(image.copy()))
            stored = encode(page_image, 'TIFF')
            width, height = page_image.size
            scale = min(595 / width, 842 / height) if height >= width else min(842 / width, 595 / height)
            page = output.new_page(width=max(50, width * scale), height=max(50, height * scale))
            page.insert_image(page.rect, stream=stored.data)
        return output.tobytes(garbage=3, deflate=True)
