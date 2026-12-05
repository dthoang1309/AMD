export type Position = 'top_left' | 'top' | 'top_right' | 'left' | 'center' | 'right' | 'bottom_left' | 'bottom' | 'bottom_right' | 'custom';
// A small line such as "Do not copy" at the top or bottom margin of each page.
export type Note = { text: string; position: 'top' | 'bottom'; align: 'left' | 'center' | 'right'; font_size: number; color: string; opacity: number };
export type Settings = {
  kind?: 'text' | 'image' | 'image_text'; image_document_id?: string | null; image_width?: number; image_aspect_ratio?: number;
  text: string; color: string; opacity: number; font_size: number; rotation: number;
  position: Position; position_x?: number; position_y?: number; template_id: 'draft' | 'confidential' | 'sample' | 'copyright' | 'personalized' | 'custom';
  layer: 'under_content' | 'under_image'; page_scope: 'all' | 'current' | 'selected'; pages: number[];
  note?: Note | null;
  schema_version: 1 | 2 | 3;
};
export type LayoutRegion = { kind: 'text' | 'table' | 'figure' | 'panel'; x0: number; y0: number; x1: number; y1: number };
// Jobs prepared before panel detection report no panel count.
// `paper` is set for raster pages whose foreground has matted (soft) edges.
export type Layout = { version: 1; counts: Partial<Record<LayoutRegion['kind'], number>>; regions: LayoutRegion[]; paper?: string };
export type DocumentInfo ={ id: string; filename: string; page_count: number; byte_size: number; expires_at: string; source_type?: 'pdf' | 'png' | 'jpeg' };
export type Job = {
  operation: 'add';
  id: string; document_id: string; filename: string; page_count: number; status: string;
  error: string | null; download_url: string | null; preview_ready: boolean; settings: Settings;
};

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...options, credentials: 'same-origin' });
  if (!response.ok) {
    let message = `Request failed (${response.status}). Please try again.`;
    try {
      const payload = await response.json();
      message = typeof payload.detail === 'string' ? payload.detail : payload.detail?.[0]?.msg || message;
    } catch { /* Preserve the readable fallback for non-JSON gateway responses. */ }
    throw new ApiError(message, response.status);
  }
  return response.json();
}
