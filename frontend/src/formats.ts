// Upload formats, matching backend/common/images.py. The server converts every
// image to PNG or JPEG (a multi-page TIFF to PDF) when it is uploaded.
export const IMAGE_EXTENSIONS = ['png', 'jpg', 'jpeg', 'jpe', 'jfif', 'webp', 'avif', 'heic', 'heif', 'gif', 'bmp', 'dib', 'tif', 'tiff'];
// Browsers cannot decode these, so they are sent as they are and converted on the server.
export const SERVER_DECODED = ['heic', 'heif', 'tif', 'tiff'];

const dotted = IMAGE_EXTENSIONS.map(extension => `.${extension}`).join(',');
export const IMAGE_ACCEPT = `image/*,${dotted}`;
export const DOCUMENT_ACCEPT = `application/pdf,.pdf,${IMAGE_ACCEPT}`;

export function extension(name: string): string {
  const match = /\.([^.]+)$/.exec(name);
  return match ? match[1].toLowerCase() : '';
}

export function isImageFile(name: string): boolean {
  return IMAGE_EXTENSIONS.includes(extension(name));
}

export function isSupportedUpload(name: string): boolean {
  return extension(name) === 'pdf' || isImageFile(name);
}
