import { useRef, useState, type ReactNode } from 'react';
import { AlignCenter, AlignLeft, AlignRight, Image as ImageIcon, LayoutGrid, Palette, ScrollText, StickyNote, Type } from 'lucide-react';
import { api, type DocumentInfo, type Note, type Settings } from './api';
import { prepareWatermarkImage } from './imageResize';
import { IMAGE_ACCEPT } from './formats';
import { COLORS, DEFAULT_NOTE, NOTE_SUGGESTIONS, POSITION_GRID, POSITION_LABELS, ROTATIONS, TEXT_SUGGESTIONS, textProblem } from './watermark';

type Change = (update: (previous: Settings) => Settings) => void;
type Props = {
  settings: Settings; onChange: Change; disabled: boolean; pageCount: number; page: number;
  onMove: (x: number, y: number) => void; onImageUploaded: (expiresAt: string) => void;
};

/** A row of mutually exclusive options. */
function Segmented<T extends string>({ label, value, options, onSelect }: {
  label: string; value: T; options: { value: T; label: string; icon?: ReactNode }[]; onSelect: (value: T) => void;
}) {
  return <div className="segmented" role="radiogroup" aria-label={label}>
    {options.map(option => <button key={option.value} type="button" role="radio" aria-checked={value === option.value}
      aria-label={option.icon && !option.label ? option.value : undefined} onClick={() => onSelect(option.value)}>
      {option.icon}{option.label}
    </button>)}
  </div>;
}

function Heading({ number, title, icon }: { number: string; title: string; icon: ReactNode }) {
  return <div className="section-heading"><h2>{number} <span>{title}</span></h2>{icon}</div>;
}

export default function WatermarkControls({ settings, onChange, disabled, pageCount, page, onMove, onImageUploaded }: Props) {
  const kind = settings.kind || 'text';
  const image = kind !== 'text';
  const fileInput = useRef<HTMLInputElement>(null);
  const lastNote = useRef<Note>(settings.note || DEFAULT_NOTE);
  const [uploading, setUploading] = useState(false);
  const [imageError, setImageError] = useState('');
  const [imageNote, setImageNote] = useState('');
  const set = <K extends keyof Settings>(key: K, value: Settings[K]) => onChange(previous => ({ ...previous, [key]: value }));
  const setNote = (update: Partial<Note>) => onChange(previous => {
    const note = { ...(previous.note || lastNote.current), ...update };
    lastNote.current = note;
    return { ...previous, note };
  });
  const textError = kind !== 'image' ? textProblem(settings.text, 60) : '';
  const noteError = settings.note ? textProblem(settings.note.text, 120) : '';
  const opacity = Math.round(settings.opacity * 100);
  const opacityLevel = opacity <= 20 ? ['faint', 'Faint'] : opacity <= 60 ? ['visible', 'Visible'] : ['bold', 'Bold'];

  async function chooseImage(file?: File) {
    if (!file) return;
    setImageError('');
    setImageNote('');
    setUploading(true);
    try {
      // Large photos and logos are scaled down here; the export never needs more detail.
      const prepared = await prepareWatermarkImage(file);
      if (prepared.resized) setImageNote(`Resized to ${prepared.width} × ${prepared.height} px to fit the watermark.`);
      const data = new FormData();
      data.append('file', prepared.file);
      const asset = await api<DocumentInfo>('/api/documents', { method: 'POST', body: data });
      if (asset.source_type === 'pdf') throw new Error('This file has several pages. Choose a single image.');
      if (asset.byte_size > 5 * 1024 * 1024) throw new Error('This image is larger than 5 MB after conversion. Choose a smaller image.');
      // HEIC and TIFF were converted on the server; measure the stored image.
      let ratio = prepared.width / Math.max(prepared.height, 1);
      if (!prepared.width) {
        const stored = await createImageBitmap(await (await fetch(`/api/documents/${asset.id}/original`, { credentials: 'same-origin' })).blob());
        ratio = stored.width / stored.height;
        stored.close();
      }
      onImageUploaded(asset.expires_at);
      onChange(previous => ({ ...previous, kind: previous.kind === 'image_text' ? 'image_text' : 'image', template_id: 'custom',
        image_document_id: asset.id, image_aspect_ratio: ratio, image_width: previous.image_width || 160 }));
    } catch (error) { setImageError((error as Error).message); }
    finally { setUploading(false); if (fileInput.current) fileInput.current.value = ''; }
  }

  return <fieldset className="watermark-controls" disabled={disabled}>
    <section><Heading number="02" title="Watermark" icon={<Type size={16} />} />
      <Segmented label="Watermark type" value={image ? 'image' : 'text'} onSelect={value => onChange(previous => ({
        ...previous, kind: value === 'text' ? 'text' : previous.kind === 'image_text' ? 'image_text' : 'image' }))}
        options={[{ value: 'text', label: 'Text', icon: <Type size={14} /> }, { value: 'image', label: 'Image', icon: <ImageIcon size={14} /> }]} />
      {!image ? <>
        <label className="field-label" htmlFor="watermark-text">Watermark text <span>{settings.text.length}/60</span></label>
        <input id="watermark-text" maxLength={60} value={settings.text} aria-invalid={!!textError} placeholder="Your watermark"
          onChange={event => onChange(previous => ({ ...previous, text: event.target.value, template_id: 'custom' }))} />
        {textError && <p className="field-error" role="status">{textError}</p>}
        <div className="chips" aria-label="Suggestions">{TEXT_SUGGESTIONS.map(suggestion => <button key={suggestion.text} type="button"
          className={settings.text === suggestion.text ? 'chip active' : 'chip'}
          onClick={() => onChange(previous => ({ ...previous, text: suggestion.text, template_id: suggestion.template }))}>{suggestion.text}</button>)}</div>
        <p className="control-note">Any language the font covers, including Vietnamese.</p>
      </> : <>
        <input ref={fileInput} type="file" accept={IMAGE_ACCEPT} className="sr-only" aria-label="Watermark image" onChange={event => void chooseImage(event.target.files?.[0])} />
        <div className="image-choice">
          {settings.image_document_id ? <img src={`/api/documents/${settings.image_document_id}/original`} alt="Watermark image" /> : <span className="image-placeholder"><ImageIcon size={20} /></span>}
          <div><strong>{settings.image_document_id ? 'Your image' : 'No image yet'}</strong><small>Any common image format. Large images are scaled down for you; transparent PNG suits logos.</small></div>
          <button type="button" className="secondary-button" disabled={uploading} onClick={() => fileInput.current?.click()}>{uploading ? 'Uploading...' : settings.image_document_id ? 'Replace' : 'Choose'}</button>
        </div>
        {imageError && <p className="field-error" role="alert">{imageError}</p>}
        {imageNote && !imageError && <p className="control-note" role="status">{imageNote}</p>}
        <label className="check-row"><input type="checkbox" checked={kind === 'image_text'} onChange={event => set('kind', event.target.checked ? 'image_text' : 'image')} />Add a caption below the image</label>
        {kind === 'image_text' && <>
          <input id="watermark-text" aria-label="Caption" maxLength={60} value={settings.text} aria-invalid={!!textError} placeholder="Caption" onChange={event => set('text', event.target.value)} />
          {textError && <p className="field-error" role="status">{textError}</p>}
        </>}
      </>}
    </section>

    <section><Heading number="03" title="Position" icon={<LayoutGrid size={16} />} />
      <div className="position-picker">
        <div className="position-grid" role="radiogroup" aria-label="Watermark position">
          {POSITION_GRID.flat().map(position => <button key={position} type="button" role="radio" aria-checked={settings.position === position}
            aria-label={POSITION_LABELS[position]} title={POSITION_LABELS[position]} onClick={() => set('position', position)}><i /></button>)}
        </div>
        <p className="control-note">{settings.position === 'custom'
          ? 'Placed by dragging. Pick a spot to snap to it.'
          : `${POSITION_LABELS[settings.position]}. Drag the outline on the preview to move it freely.`} It always stays inside the page.</p>
      </div>
      {settings.position === 'custom' && <div className="dual-fields">
        <div><label className="field-label" htmlFor="position-x">Across <span>%</span></label><input id="position-x" type="number" min={0} max={100} step={1} value={Math.round(settings.position_x ?? 50)} onChange={event => onMove(Math.max(0, Math.min(100, Number(event.target.value))), settings.position_y ?? 50)} /></div>
        <div><label className="field-label" htmlFor="position-y">Down <span>%</span></label><input id="position-y" type="number" min={0} max={100} step={1} value={Math.round(settings.position_y ?? 50)} onChange={event => onMove(settings.position_x ?? 50, Math.max(0, Math.min(100, Number(event.target.value))))} /></div>
      </div>}
    </section>

    <section><Heading number="04" title="Style" icon={<Palette size={16} />} />
      {kind !== 'image' && <>
        <span className="field-label" id="color-label">Color <span>{settings.color.toUpperCase()}</span></span>
        <div className="swatches" role="radiogroup" aria-labelledby="color-label">
          {COLORS.map(color => <button key={color.value} type="button" role="radio" aria-checked={settings.color.toLowerCase() === color.value} aria-label={color.name} title={color.name} style={{ background: color.value }} onClick={() => set('color', color.value)} />)}
          <label className="swatch-custom" title="Custom color"><input type="color" aria-label="Custom color" value={settings.color} onChange={event => set('color', event.target.value)} /></label>
        </div>
      </>}
      <div className="dual-fields">
        {kind !== 'image' && <div><label className="field-label" htmlFor="font-size">{kind === 'image_text' ? 'Caption size' : 'Size'} <span>pt</span></label><input id="font-size" type="number" min={12} max={120} value={settings.font_size} onChange={event => set('font_size', Math.max(12, Math.min(120, Number(event.target.value) || 12)))} /></div>}
        {image && <div><label className="field-label" htmlFor="image-width">Image width <span>{settings.image_width || 160} pt</span></label><input id="image-width" type="range" min={24} max={400} value={settings.image_width || 160} onChange={event => set('image_width', Number(event.target.value))} /></div>}
      </div>
      <label className="field-label" htmlFor="opacity">Opacity <span>{opacity}%</span></label>
      <div className="opacity-control">
        <input id="opacity" type="range" min={0} max={100} step={1} aria-valuetext={`${opacity} percent opacity`} aria-describedby="opacity-help" value={opacity} onChange={event => set('opacity', Number(event.target.value) / 100)} />
        <div id="opacity-help" className={`opacity-feedback opacity-${opacityLevel[0]}`} role="status" aria-live="polite" aria-atomic="true">
          <span className="opacity-level">{opacityLevel[1]}</span><p>Text and artwork stay above the watermark.</p>
        </div>
      </div>
      <label className="field-label" htmlFor="rotation">Rotation <span>{settings.rotation}°</span></label>
      <div className="chips">{ROTATIONS.map(angle => <button key={angle} type="button" className={settings.rotation === angle ? 'chip active' : 'chip'} onClick={() => set('rotation', angle)}>{angle}°</button>)}</div>
      <input id="rotation" type="range" min={-90} max={90} value={settings.rotation} onChange={event => set('rotation', Number(event.target.value))} />
    </section>

    <section><Heading number="05" title="Note line" icon={<StickyNote size={16} />} />
      <p className="section-caption">One small italic line, printed on top of the page content.</p>
      <label className="check-row"><input type="checkbox" checked={!!settings.note} onChange={event => onChange(previous => ({ ...previous, note: event.target.checked ? lastNote.current : null }))} />Add a small note to each page</label>
      {settings.note && <>
        <label className="field-label" htmlFor="note-text">Note <span>{settings.note.text.length}/120</span></label>
        <input id="note-text" maxLength={120} value={settings.note.text} aria-invalid={!!noteError} placeholder="This document may not be copied" onChange={event => setNote({ text: event.target.value })} />
        {noteError && <p className="field-error" role="status">{noteError}</p>}
        <div className="chips" aria-label="Note suggestions">{NOTE_SUGGESTIONS.map(text => <button key={text} type="button" className={settings.note?.text === text ? 'chip active' : 'chip'} onClick={() => setNote({ text })}>{text}</button>)}</div>
        <div className="note-layout">
          <Segmented label="Note position" value={settings.note.position} onSelect={position => setNote({ position })}
            options={[{ value: 'top', label: 'Top' }, { value: 'bottom', label: 'Bottom' }]} />
          <Segmented label="Note alignment" value={settings.note.align} onSelect={align => setNote({ align })}
            options={[{ value: 'left', label: '', icon: <AlignLeft size={14} /> }, { value: 'center', label: '', icon: <AlignCenter size={14} /> }, { value: 'right', label: '', icon: <AlignRight size={14} /> }]} />
          <label className="note-size"><span>Size</span><input aria-label="Note size in points" type="number" min={6} max={24} value={settings.note.font_size} onChange={event => setNote({ font_size: Math.max(6, Math.min(24, Number(event.target.value) || 6)) })} /></label>
        </div>
      </>}
    </section>

    <section><Heading number="06" title="Pages" icon={<ScrollText size={16} />} />
      <Segmented label="Apply watermark to" value={settings.page_scope} onSelect={scope => onChange(previous => ({ ...previous, page_scope: scope, pages: scope === 'selected' ? [page + 1] : [] }))}
        options={[{ value: 'all', label: 'All pages' }, { value: 'current', label: `Page ${page + 1}` }, { value: 'selected', label: 'Choose' }]} />
      {settings.page_scope === 'selected' && <>
        <p className="control-note">Tick the pages to watermark. Other pages stay unchanged.</p>
        <div className="page-checkboxes">{Array.from({ length: pageCount }, (_, index) => index + 1).map(number => <label key={number}><input type="checkbox" checked={settings.pages.includes(number)}
          onChange={event => set('pages', event.target.checked ? [...settings.pages, number].sort((a, b) => a - b) : settings.pages.filter(value => value !== number))} />Page {number}</label>)}</div>
        {!settings.pages.length && <p className="field-error" role="status">Select at least one page.</p>}
      </>}
    </section>
  </fieldset>;
}
