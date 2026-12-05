import { describe, expect, it } from 'vitest';
import { fittedPageWidth } from './ZoomPreview';

describe('fittedPageWidth', () => {
  it('fits a portrait page to the docked preview height so the whole page shows', () => {
    // 800 x 600 viewport, A4 portrait: height decides (576 / 1.414 ≈ 407 px wide).
    expect(fittedPageWidth({ width: 800, height: 600 }, 1, 842 / 595)).toBeCloseTo(576 / (842 / 595));
  });

  it('uses the width for wide pages and on phones, where the height is not fixed', () => {
    expect(fittedPageWidth({ width: 500, height: 900 }, 1, 595 / 842)).toBe(500);
    expect(fittedPageWidth({ width: 360, height: 0 }, 1, 842 / 595)).toBe(360);
  });

  it('splits the width between two pages when comparing, and never exceeds 700 px', () => {
    expect(fittedPageWidth({ width: 818, height: 0 }, 2)).toBe(400);
    expect(fittedPageWidth({ width: 2000, height: 0 }, 1)).toBe(700);
  });
});
