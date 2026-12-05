import { useState } from 'react';
import { Bookmark, BookmarkPlus, Image as ImageIcon, Trash2, Type } from 'lucide-react';
import type { Settings } from './api';
import { POSITION_LABELS, settingsProblem, upgradeSettings } from './watermark';

export type SavedTemplate = { id: string; name: string; settings: Settings; expires?: string };
const storageKey = 'cleardoc.templates.v1';

export function readTemplates(): SavedTemplate[] {
  try {
    const data = JSON.parse(localStorage.getItem(storageKey) || '[]');
    return Array.isArray(data) ? data.filter(t => typeof t?.id === 'string' && typeof t?.name === 'string' && typeof t?.settings?.text === 'string')
      .slice(0, 20).map(t => ({ ...t, settings: upgradeSettings(t.settings) })) : [];
  } catch { return []; }
}

export function describeTemplate(settings: Settings): string {
  const kind = settings.kind === 'image_text' ? 'Image and caption' : settings.kind === 'image' ? 'Image' : `“${settings.text}”`;
  return [kind, POSITION_LABELS[settings.position] || 'Custom', settings.note ? 'note' : ''].filter(Boolean).join(' · ');
}

/** Saved watermark setups: everything except the document and its pages. */
export default function TemplateLibrary({ settings, disabled, imageExpires, onApply }: {
  settings: Settings; disabled: boolean; imageExpires?: string; onApply: (settings: Settings) => void;
}) {
  const [items, setItems] = useState(readTemplates);
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  function persist(next: SavedTemplate[]) {
    try { localStorage.setItem(storageKey, JSON.stringify(next)); setItems(next); return true; }
    catch { setError('Could not save templates in this browser. Check browser storage.'); return false; }
  }
  function save() {
    setError('');
    if (!name.trim()) { setError('Give your template a name.'); return; }
    const problem = settingsProblem({ ...settings, page_scope: 'all', pages: [] });
    if (problem) { setError(problem); return; }
    if (items.length >= 20) { setError('You can save up to 20 templates. Remove one first.'); return; }
    const image = !!settings.kind && settings.kind !== 'text';
    const saved: SavedTemplate = { id: crypto.randomUUID(), name: name.trim().slice(0, 40),
      settings: upgradeSettings({ ...settings, page_scope: 'all', pages: [] }), expires: image ? imageExpires : undefined };
    if (persist([...items, saved])) { setNaming(false); setName(''); }
  }
  return <section className="template-library">
    <div className="section-heading"><h2>07 <span>Your templates</span></h2><Bookmark size={16} /></div>
    {items.length ? <div className="saved-template-list">{items.map(item => {
      const expired = !!item.expires && Date.parse(item.expires) <= Date.now();
      const image = !!item.settings.kind && item.settings.kind !== 'text';
      return <div className="saved-template" key={item.id}>
        <button type="button" disabled={disabled || expired} title={expired ? 'Its image expired. Save this template again with a new image.' : `Use ${item.name}`} onClick={() => onApply(item.settings)}>
          <span className="template-icon" aria-hidden="true">{image ? <ImageIcon size={16} /> : <Type size={16} />}</span>
          <span><strong>{item.name}</strong><small>{expired ? 'Image expired' : describeTemplate(item.settings)}</small></span>
        </button>
        <button type="button" className="delete-template" aria-label={`Delete template ${item.name}`} disabled={disabled} onClick={() => persist(items.filter(t => t.id !== item.id))}><Trash2 size={15} /></button>
      </div>;
    })}</div> : <p className="section-caption">Save this watermark, its style, position and note to reuse them on other documents.</p>}
    {naming ? <div className="save-template-row">
      <input aria-label="Template name" maxLength={40} value={name} autoFocus placeholder="Template name" onChange={event => setName(event.target.value)} onKeyDown={event => { if (event.key === 'Enter') save(); if (event.key === 'Escape') setNaming(false); }} />
      <button type="button" className="primary-button" disabled={disabled} onClick={save}>Save</button>
      <button type="button" className="secondary-button" onClick={() => { setNaming(false); setError(''); }}>Cancel</button>
    </div> : <button type="button" className="add-template-button" disabled={disabled} onClick={() => { setNaming(true); setError(''); }}><BookmarkPlus size={16} /> Save as template</button>}
    {error && <p className="field-error" role="alert">{error}</p>}
    <p className="control-note">Saved in this browser. A template with an image works until that image expires, 24 hours after upload.</p>
  </section>;
}
