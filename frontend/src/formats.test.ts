import { describe, expect, it } from 'vitest';
import { DOCUMENT_ACCEPT, isImageFile, isSupportedUpload } from './formats';

describe('upload formats', () => {
  it('accepts PDF and every common image format, whatever the letter case', () => {
    for (const name of ['report.pdf', 'scan.PNG', 'photo.jpg', 'photo.JPEG', 'shot.webp', 'cover.avif', 'IMG_0001.HEIC', 'img.heif', 'anim.gif', 'old.bmp', 'fax.tif', 'scan.tiff', 'x.jfif']) {
      expect(isSupportedUpload(name), name).toBe(true);
    }
  });

  it('refuses documents, vectors and files without an extension', () => {
    for (const name of ['notes.docx', 'logo.svg', 'archive.zip', 'README', 'image.png.exe']) {
      expect(isSupportedUpload(name), name).toBe(false);
    }
    expect(isImageFile('report.pdf')).toBe(false);
  });

  it('lets the file picker offer HEIC and TIFF, which browsers do not list as image types', () => {
    expect(DOCUMENT_ACCEPT).toContain('.heic');
    expect(DOCUMENT_ACCEPT).toContain('.tiff');
    expect(DOCUMENT_ACCEPT).toContain('application/pdf');
  });
});
