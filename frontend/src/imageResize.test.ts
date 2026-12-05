import { describe, expect, it } from 'vitest';
import { WATERMARK_IMAGE_SIDE, fitWithin, prepareWatermarkImage } from './imageResize';

describe('fitWithin', () => {
  it('scales a large image down to the longest side, keeping its shape', () => {
    expect(fitWithin(12000, 8000, WATERMARK_IMAGE_SIDE)).toEqual({ width: 2000, height: 1333, scaled: true });
    expect(fitWithin(3000, 6000, WATERMARK_IMAGE_SIDE)).toEqual({ width: 1000, height: 2000, scaled: true });
  });

  it('never enlarges a small image', () => {
    expect(fitWithin(640, 480, WATERMARK_IMAGE_SIDE)).toEqual({ width: 640, height: 480, scaled: false });
  });
});

describe('prepareWatermarkImage', () => {
  it('rejects files that are not raster images before decoding them', async () => {
    await expect(prepareWatermarkImage(new File(['<svg/>'], 'logo.svg'))).rejects.toThrow('Choose an image');
  });
});
