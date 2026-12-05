import { beforeEach, describe, expect, it } from 'vitest';
import { readWorkspace, saveWorkspace, type Workspace } from './workspace';

const key = 'cleardoc.workspace.v1';

class MemoryStorage {
  private values = new Map<string, string>();
  getItem(name: string) { return this.values.get(name) ?? null; }
  setItem(name: string, value: string) { this.values.set(name, value); }
  removeItem(name: string) { this.values.delete(name); }
}

function stored(overrides: Record<string, unknown> = {}) {
  return {
    version: 2,
    document: { id: 'doc-1', filename: 'report.pdf', page_count: 3, byte_size: 1000, expires_at: '2026-12-01T00:00:00Z', source_type: 'pdf' },
    settings: { text: 'DRAFT', color: '#64746c', opacity: 0.2, font_size: 60, rotation: 45, position: 'center', template_id: 'draft', layer: 'under_content', page_scope: 'all', pages: [], schema_version: 2 },
    job: null,
    page: 0,
    view: 'result',
    pendingRequest: null,
    ...overrides,
  };
}

function put(value: unknown) {
  sessionStorage.setItem(key, JSON.stringify(value));
}

beforeEach(() => {
  Object.defineProperty(globalThis, 'sessionStorage', { value: new MemoryStorage(), configurable: true });
});

describe('readWorkspace', () => {
  it('returns null when nothing is saved or the data is unreadable', () => {
    expect(readWorkspace()).toBeNull();
    sessionStorage.setItem(key, '{not json');
    expect(readWorkspace()).toBeNull();
  });

  it('rejects a saved page outside the document', () => {
    put(stored({ page: 3 }));
    expect(readWorkspace()).toBeNull();
    put(stored({ page: -1 }));
    expect(readWorkspace()).toBeNull();
  });

  it('rejects unknown versions and views', () => {
    put(stored({ version: 9 }));
    expect(readWorkspace()).toBeNull();
    put(stored({ view: 'edit' }));
    expect(readWorkspace()).toBeNull();
  });

  it('upgrades version 1 drafts and chooses the layer from the file type', () => {
    put(stored({ version: 1, settings: { text: 'OLD', layer: 'front' } }));
    const pdf = readWorkspace()!;
    expect(pdf.version).toBe(2);
    expect(pdf.settings).toMatchObject({ text: 'OLD', layer: 'under_content', page_scope: 'all', pages: [] });

    put(stored({ document: { ...stored().document, source_type: 'png', page_count: 1 }, settings: { text: 'IMG', layer: 'behind' } }));
    expect(readWorkspace()!.settings.layer).toBe('under_image');
  });

  it('drops jobs from removed operations', () => {
    put(stored({ job: { id: 'job-1', operation: 'analyze' }, pendingRequest: { signature: 's', id: 'r' } }));
    const workspace = readWorkspace()!;
    expect(workspace.job).toBeNull();
    expect(workspace.pendingRequest).toBeNull();
  });
});

describe('saveWorkspace', () => {
  it('never stores the signed download URL', () => {
    const workspace = stored({ job: { id: 'job-1', operation: 'add', status: 'COMPLETED', download_url: '/api/jobs/job-1/download?token=secret' } }) as unknown as Workspace;
    expect(saveWorkspace(workspace)).toBe(true);
    const raw = sessionStorage.getItem(key)!;
    expect(raw).not.toContain('token=secret');
    expect(JSON.parse(raw).job.download_url).toBeNull();
    expect(readWorkspace()!.job!.id).toBe('job-1');
  });

  it('clears the workspace and reports unavailable storage', () => {
    put(stored());
    expect(saveWorkspace(null)).toBe(true);
    expect(sessionStorage.getItem(key)).toBeNull();
    Object.defineProperty(globalThis, 'sessionStorage', {
      value: { setItem() { throw new Error('quota'); }, removeItem() { throw new Error('blocked'); } },
      configurable: true,
    });
    expect(saveWorkspace(stored() as unknown as Workspace)).toBe(false);
  });
});
