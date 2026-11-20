import type { DocumentInfo, Job, Settings } from './api';

export type Workspace = {
  version: 2;
  document: DocumentInfo;
  settings: Settings;
  job: Job | null;
  page: number;
  view: 'result' | 'compare';
  pendingRequest: { signature: string; id: string } | null;
};
const key = 'cleardoc.workspace.v1';

export function readWorkspace(): Workspace | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) || 'null');
    if (!saved || ![1, 2].includes(saved.version) || typeof saved.document?.id !== 'string' ||
        typeof saved.settings?.text !== 'string' ||
        !Number.isInteger(saved.page) || saved.page < 0 || saved.page >= saved.document.page_count ||
        !['result', 'compare'].includes(saved.view)) return null;
    saved.version = 2;
    const image = saved.document.source_type === 'png' || saved.document.source_type === 'jpeg';
    saved.settings = { page_scope: 'all', pages: [], ...saved.settings, layer: image ? 'under_image' : 'under_content' };
    if (saved.job && saved.job.operation !== 'add') { saved.job = null; saved.pendingRequest = null; }
    return saved;
  } catch { return null; }
}

export function saveWorkspace(workspace: Workspace | null): boolean {
  try {
    if (workspace) {
      // Store references and editing state, never file bytes or signed URLs.
      sessionStorage.setItem(key, JSON.stringify({ ...workspace, job: workspace.job ? { ...workspace.job, download_url: null } : null }));
    } else sessionStorage.removeItem(key);
    return true;
  } catch { return false; }
}
