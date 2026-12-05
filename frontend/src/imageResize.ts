import { SERVER_DECODED, extension, isImageFile } from './formats';

// Watermark images are drawn at most 1,600 px wide or tall (backend/common/image_stamp.py),
// so a larger photo or logo is scaled down in the browser before upload. That keeps it
// under the 5 MB asset limit and the server's image limits without losing export detail.
export const WATERMARK_IMAGE_SIDE = 2000;
export const WATERMARK_IMAGE_BYTES = 5 * 1024 * 1024;
export const WATERMARK_SOURCE_BYTES = 50 * 1024 * 1024;   // Larger files are not worth decoding.

/** Dimensions scaled to fit within `maxSide`, never enlarged. */
export function fitWithin(width: number, height: number, maxSide: number) {
  const scale = Math.min(1, maxSide / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)), scaled: scale < 1 };
}

// width and height are 0 when only the server can decode the file (HEIC, TIFF).
export type PreparedImage = { file: File; width: number; height: number; resized: boolean };

/**
 * Return the image ready to upload: unchanged when it is already small enough,
 * otherwise redrawn at a smaller size. JPEG stays JPEG; every other format the
 * browser can decode becomes PNG, so transparency survives. HEIC and TIFF are
 * sent as they are for the server to convert. EXIF orientation is applied.
 */
export async function prepareWatermarkImage(file: File): Promise<PreparedImage> {
  const type = extension(file.name);
  if (!isImageFile(file.name)) throw new Error('Choose an image: PNG, JPEG, WebP, AVIF, HEIC, GIF, BMP or TIFF.');
  if (file.size > WATERMARK_SOURCE_BYTES) throw new Error('Choose an image smaller than 50 MB.');
  const jpeg = ['jpg', 'jpeg', 'jpe', 'jfif'].includes(type);
  const keepsFormat = jpeg || type === 'png';
  let bitmap: ImageBitmap;
  try { bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' }); }
  catch {
    if (SERVER_DECODED.includes(type) && file.size <= 20 * 1024 * 1024) return { file, width: 0, height: 0, resized: false };
    throw new Error('This image could not be read. Try a PNG or JPEG.');
  }
  try {
    const ratio = bitmap.width / bitmap.height;
    if (ratio < .01 || ratio > 100) throw new Error('This image is too narrow or wide.');
    let size = fitWithin(bitmap.width, bitmap.height, WATERMARK_IMAGE_SIDE);
    if (keepsFormat && !size.scaled && file.size <= WATERMARK_IMAGE_BYTES) return { file, width: bitmap.width, height: bitmap.height, resized: false };
    // Shrink until the encoded file fits the asset limit.
    for (let attempt = 0; attempt < 6; attempt += 1) {
      const canvas = document.createElement('canvas');
      canvas.width = size.width;
      canvas.height = size.height;
      const context = canvas.getContext('2d');
      if (!context) throw new Error('Your browser cannot resize this image.');
      context.imageSmoothingQuality = 'high';
      context.drawImage(bitmap, 0, 0, size.width, size.height);
      const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, jpeg ? 'image/jpeg' : 'image/png', .9));
      if (!blob) throw new Error('Your browser cannot resize this image.');
      if (blob.size <= WATERMARK_IMAGE_BYTES) {
        const name = file.name.replace(/\.[^.]+$/, '') + (jpeg ? '.jpg' : '.png');
        return { file: new File([blob], name, { type: blob.type }), width: size.width, height: size.height, resized: size.scaled };
      }
      size = fitWithin(size.width, size.height, Math.max(size.width, size.height) * .75);
    }
    throw new Error('This image is still larger than 5 MB after resizing. Try a simpler image.');
  } finally { bitmap.close(); }
}
