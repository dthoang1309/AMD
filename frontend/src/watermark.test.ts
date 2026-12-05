import { describe, expect, it } from 'vitest';
import type { Settings } from './api';
import { MARGIN, POSITION_GRID, fitScale, noteSize, placementCentre, requestSettings, rotatedBox, settingsProblem, textProblem, upgradeSettings } from './watermark';

const page = { width: 595, height: 842 };
const box = { width: 200, height: 80 };
const base: Settings = { kind: 'text', text: 'DRAFT', color: '#64746c', opacity: .2, font_size: 60, rotation: 45, position: 'center', template_id: 'draft', layer: 'under_content', page_scope: 'all', pages: [], note: null, schema_version: 3 };

describe('placementCentre', () => {
  it('puts each preset on its side or corner, touching the margins', () => {
    const centres = POSITION_GRID.flat().map(position => placementCentre({ position }, page, box));
    const xs = [MARGIN + 100, page.width / 2, page.width - MARGIN - 100];
    const ys = [MARGIN + 40, page.height / 2, page.height - MARGIN - 40];
    centres.forEach((centre, index) => {
      expect(centre.x).toBeCloseTo(xs[index % 3]);
      expect(centre.y).toBeCloseTo(ys[Math.floor(index / 3)]);
    });
  });

  it('clamps a dragged watermark so it never crosses the page margin', () => {
    expect(placementCentre({ position: 'custom', position_x: 0, position_y: 100 }, page, box)).toEqual({ x: MARGIN + 100, y: page.height - MARGIN - 40 });
    const free = placementCentre({ position: 'custom', position_x: 30, position_y: 65 }, page, box);
    expect(free.x).toBeCloseTo(page.width * .3);
    expect(free.y).toBeCloseTo(page.height * .65);
  });
});

describe('fitting', () => {
  it('shrinks only a watermark wider or taller than the page allows', () => {
    expect(fitScale(page, box)).toBe(1);
    expect(fitScale(page, { width: 1094, height: 80 })).toBeCloseTo(.5);
  });

  it('measures the rotated bounding box', () => {
    const turned = rotatedBox(200, 80, 90);
    expect(turned.width).toBeCloseTo(80);
    expect(turned.height).toBeCloseTo(200);
  });

  it('shrinks a long note to fit between the side margins', () => {
    const note = { text: 'x', position: 'bottom' as const, align: 'center' as const, font_size: 12, color: '#000000', opacity: 1 };
    expect(noteSize(note, page.width, 10)).toBe(12);
    expect(noteSize(note, page.width, 100)).toBeCloseTo((page.width - MARGIN * 2) / 100);
  });
});

describe('validation', () => {
  it('accepts English and Vietnamese, rejects empty, multi-line and over-long text', () => {
    expect(textProblem('Tài liệu này không được phép sao chép', 120)).toBe('');
    expect(textProblem('BẢN NHÁP', 60)).toBe('');
    expect(textProblem('   ', 60)).not.toBe('');
    expect(textProblem('ONE\nTWO', 60)).not.toBe('');
    expect(textProblem('x'.repeat(61), 60)).not.toBe('');
  });

  it('needs an image for image watermarks and valid note text', () => {
    expect(settingsProblem(base)).toBe('');
    expect(settingsProblem({ ...base, kind: 'image' })).toMatch(/image/);
    expect(settingsProblem({ ...base, note: { text: ' ', position: 'top', align: 'left', font_size: 9, color: '#000000', opacity: 1 } })).toMatch(/Note/);
    expect(settingsProblem({ ...base, page_scope: 'selected', pages: [] })).toMatch(/page/);
  });
});

describe('requestSettings', () => {
  it('drops a leftover image from text watermarks and resolves the current page', () => {
    const sent = requestSettings({ ...base, image_document_id: '00000000-0000-0000-0000-000000000001', page_scope: 'current', text: ' DRAFT ' }, 'under_image', 3);
    expect(sent).toMatchObject({ image_document_id: null, pages: [3], layer: 'under_image', text: 'DRAFT', note: null, schema_version: 3 });
  });

  it('upgrades settings saved before notes existed', () => {
    const legacy = { ...base, schema_version: 2 } as Settings;
    delete legacy.note;
    expect(upgradeSettings(legacy)).toMatchObject({ note: null, schema_version: 3 });
  });
});
