import type { Note, Position, Settings } from './api';

// Mirrors backend/common/placement.py and fonts.py so the preview matches the export.
export const MARGIN = 24;                 // Points kept clear at every page edge.
export const FONT_FAMILY = '"Noto Sans", sans-serif';
export const FONT_ASCENDER = 1.069;       // Noto Sans metrics, in em.
export const FONT_DESCENDER = -0.293;
export const LINE_HEIGHT = FONT_ASCENDER - FONT_DESCENDER;

export const POSITION_GRID: Position[][] = [
  ['top_left', 'top', 'top_right'],
  ['left', 'center', 'right'],
  ['bottom_left', 'bottom', 'bottom_right'],
];
export const POSITION_LABELS: Record<Position, string> = {
  top_left: 'Top left', top: 'Top', top_right: 'Top right', left: 'Left', center: 'Center', right: 'Right',
  bottom_left: 'Bottom left', bottom: 'Bottom', bottom_right: 'Bottom right', custom: 'Custom',
};
export const TEXT_SUGGESTIONS: { text: string; template: Settings['template_id'] }[] = [
  { text: 'DRAFT', template: 'draft' }, { text: 'CONFIDENTIAL', template: 'confidential' },
  { text: 'SAMPLE', template: 'sample' }, { text: 'COPY', template: 'custom' },
];
export const NOTE_SUGGESTIONS = ['Do not copy or distribute', 'For internal use only', '© 2026 Your Studio'];
export const COLORS: { value: string; name: string }[] = [
  { value: '#64746c', name: 'Slate green' }, { value: '#2f6f4f', name: 'Forest' }, { value: '#b35a50', name: 'Brick red' },
  { value: '#3b5f9a', name: 'Blue' }, { value: '#1f2a24', name: 'Ink' },
];
export const ROTATIONS = [0, 45, 90, -45];
export const DEFAULT_NOTE: Note = { text: 'Do not copy or distribute', position: 'bottom', align: 'center', font_size: 9, color: '#5f5e5a', opacity: .9 };

export type Size = { width: number; height: number };

/** Shrink factor (at most 1) that keeps a rotated watermark inside the margins. */
export function fitScale(page: Size, box: Size): number {
  return Math.min(1, (page.width - MARGIN * 2) / Math.max(box.width, 1), (page.height - MARGIN * 2) / Math.max(box.height, 1));
}

/** Centre of the watermark's (already scaled) bounding box, in page units, always inside the margins. */
export function placementCentre(settings: Pick<Settings, 'position' | 'position_x' | 'position_y'>, page: Size, box: Size) {
  const left = MARGIN + box.width / 2, right = page.width - MARGIN - box.width / 2;
  const top = MARGIN + box.height / 2, bottom = page.height - MARGIN - box.height / 2;
  const position = settings.position;
  let x: number, y: number;
  if (position === 'custom') {
    x = page.width * (settings.position_x ?? 50) / 100;
    y = page.height * (settings.position_y ?? 50) / 100;
  } else {
    x = position.endsWith('left') ? left : position.endsWith('right') ? right : page.width / 2;
    y = position.startsWith('top') ? top : position.startsWith('bottom') ? bottom : page.height / 2;
  }
  return { x: Math.max(left, Math.min(right, x)), y: Math.max(top, Math.min(bottom, y)) };
}

/** Bounding box of a rectangle rotated by `degrees`. */
export function rotatedBox(width: number, height: number, degrees: number): Size {
  const angle = Math.abs(degrees * Math.PI / 180);
  return { width: width * Math.cos(angle) + height * Math.sin(angle), height: width * Math.sin(angle) + height * Math.cos(angle) };
}

/** Font size that keeps a note on one line between the side margins. */
export function noteSize(note: Note, pageWidth: number, unitWidth: number): number {
  return Math.min(note.font_size, (pageWidth - MARGIN * 2) / Math.max(unitWidth, 1e-6));
}

/** A readable problem with user text, or '' when it can be sent (the server checks font coverage). */
export function textProblem(text: string, limit: number): string {
  const value = text.trim();
  if (!value) return 'Enter some text.';
  if (/\p{C}/u.test(value)) return 'Use a single line without control characters.';
  if (value.length > limit) return `Use at most ${limit} characters.`;
  return '';
}

/** What still blocks applying these settings, or '' when they are complete. */
export function settingsProblem(settings: Settings): string {
  const kind = settings.kind || 'text';
  if (kind !== 'text' && !settings.image_document_id) return 'Choose an image for your watermark.';
  const text = kind !== 'image' ? textProblem(settings.text, 60) : '';
  if (text) return `Watermark text: ${text}`;
  const note = settings.note ? textProblem(settings.note.text, 120) : '';
  if (note) return `Note: ${note}`;
  if (settings.page_scope === 'selected' && !settings.pages.length) return 'Select at least one page.';
  return '';
}

/** The settings a job is submitted with: image fields only for image watermarks. */
export function requestSettings(settings: Settings, layer: Settings['layer'], currentPage: number): Settings {
  const image = !!settings.kind && settings.kind !== 'text';
  return {
    ...upgradeSettings(settings), layer,
    text: settings.kind === 'image' ? (settings.text.trim() || 'DRAFT') : settings.text.trim(),
    image_document_id: image ? settings.image_document_id : null,
    pages: settings.page_scope === 'current' ? [currentPage] : settings.page_scope === 'all' ? [] : settings.pages,
    note: settings.note ? { ...settings.note, text: settings.note.text.trim() } : null,
  };
}

/** Settings saved by earlier versions gain the fields this version sends. */
export function upgradeSettings(settings: Settings): Settings {
  return { ...settings, note: settings.note ?? null, schema_version: 3 };
}
