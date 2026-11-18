import { useRef, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { api, type DocumentInfo, type Settings } from './api';

type SavedTemplate = { id: string; name: string; settings: Settings; expires?: string };
const storageKey = 'cleardoc.templates.v1';
function read(): SavedTemplate[] {
  try {
    const data = JSON.parse(localStorage.getItem(storageKey) || '[]');
    return Array.isArray(data) ? data.filter(t => typeof t?.id === 'string' && typeof t?.name === 'string' && typeof t?.settings?.text === 'string').slice(0, 20) : [];
  } catch { return []; }
}
export default function CustomTemplates({ settings, disabled, onSelect }: {
  settings: Settings; disabled: boolean; onSelect: (settings: Settings) => void;
}) {
  const [items, setItems] = useState(read);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [kind, setKind] = useState<'text' | 'image' | 'image_text'>('text');
  const [text, setText] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  function persist(next: SavedTemplate[]) {
    try { localStorage.setItem(storageKey, JSON.stringify(next)); setItems(next); return true; }
    catch { setError('Could not save templates in this browser. Check browser storage.'); return false; }
  }
  async function save() {
    setError('');
    if (!name.trim()) { setError('Give your template a name.'); return; }
    if (kind !== 'image' && !/^[\x20-\x7E]{1,60}$/.test(text.trim())) { setError('Enter up to 60 printable English letters, numbers or symbols.'); return; }
    if (kind !== 'text' && (!file || !/\.(png|jpe?g)$/i.test(file.name) || file.size > 5*1024*1024)) { setError('Choose a PNG or JPEG image up to 5 MB.'); return; }
    if (items.length >= 20) { setError('You can save up to 20 templates. Remove a template first.'); return; }
    setBusy(true);
    try {
      let asset: DocumentInfo | undefined;
      let ratio = 1;
      if (kind !== 'text' && file) {
        const bitmap = await createImageBitmap(file);
        ratio = bitmap.width / bitmap.height; bitmap.close();
        if (ratio < .01 || ratio > 100) throw new Error('This image is too narrow or wide.');
        const data = new FormData(); data.append('file', file);
        asset = await api<DocumentInfo>('/api/documents', { method: 'POST', body: data });
      }
      const nextSettings: Settings = { ...settings, kind, template_id: 'custom', text: kind === 'image' ? 'DRAFT' : text.trim(),
        image_document_id: asset?.id || null, image_aspect_ratio: ratio, image_width: 160,
        rotation: kind === 'text' ? settings.rotation : 0 };
      const next = { id: crypto.randomUUID(), name: name.trim(), settings: nextSettings, expires: asset?.expires_at };
      if (persist([...items, next])) { onSelect(nextSettings); setOpen(false); setFile(null); }
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  return <div className="custom-templates">
    <div className="saved-template-list">{items.map(item => {
      const expired = !!item.expires && Date.parse(item.expires) <= Date.now();
      return <div className="saved-template" key={item.id}>
        <button disabled={disabled || busy || expired} title={expired ? 'Image expired. Add this template again.' : item.name} onClick={() => onSelect(item.settings)}>
          {item.settings.kind !== 'text' && item.settings.image_document_id && !expired ? <img src={`/api/documents/${item.settings.image_document_id}/original`} alt="" /> : <span className="template-text-icon">Aa</span>}
          <span><strong>{item.name}</strong><small>{expired ? 'Image expired — upload again' : item.settings.kind === 'image_text' ? 'Image + text' : item.settings.kind === 'image' ? 'Logo / image' : 'Text'}</small></span>
        </button>
        <button className="delete-template" aria-label={`Delete template ${item.name}`} disabled={disabled || busy} onClick={() => persist(items.filter(t => t.id !== item.id))}><Trash2 size={15} /></button>
      </div>;
    })}</div>
    <button type="button" className="add-template-button" disabled={disabled || busy} aria-expanded={open} onClick={() => { setOpen(!open); setName(''); setText(settings.text); setError(''); }}><Plus size={16} /> Add template</button>
    {open && <fieldset className="template-editor" disabled={disabled || busy}>
      <label htmlFor="template-name">Template name</label><input id="template-name" maxLength={40} value={name} onChange={e => setName(e.target.value)} placeholder="My brand watermark" />
      <label htmlFor="template-kind">Template type</label><select id="template-kind" value={kind} onChange={e => setKind(e.target.value as typeof kind)}><option value="text">Text</option><option value="image">Logo / image</option><option value="image_text">Image + text</option></select>
      {kind !== 'text' && <><label htmlFor="template-choose-file">Logo or image</label><input ref={fileInput} id="template-file" type="file" accept="image/png,image/jpeg" style={{ display: 'none' }} onChange={e => setFile(e.target.files?.[0] || null)} /><div className="template-file-picker"><button id="template-choose-file" type="button" onClick={() => fileInput.current?.click()}>Choose image</button><span title={file?.name} aria-live="polite">{file?.name || 'No image selected'}</span></div><small>PNG or JPEG, up to 5 MB. Use transparent PNG for logos. Images expire after 24 hours.</small></>}
      {kind !== 'image' && <><label htmlFor="template-caption">{kind === 'text' ? 'Watermark text' : 'Caption below image'}</label><input id="template-caption" maxLength={60} value={text} onChange={e => setText(e.target.value)} /><small>English letters, numbers and symbols.</small></>}
      <button type="button" className="primary-button" onClick={() => void save()}>{busy ? 'Saving...' : 'Save and use template'}</button>
    </fieldset>}
    {error && <p className="template-error" role="alert">{error}</p>}
    <p className="control-note">Saved in this browser. Image templates are available only in the upload session until they expire.</p>
  </div>;
}
