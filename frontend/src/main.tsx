import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowDownToLine, ArrowRight, Check, ChevronLeft, ChevronRight, FileText, LoaderCircle, LockKeyhole, ShieldCheck, SlidersHorizontal, Sparkles, Stamp, Upload, X } from 'lucide-react';
import { api, ApiError, type DocumentInfo, type Job, type Settings } from './api';
import { readWorkspace, saveWorkspace } from './workspace';
import PdfPage from './PdfPage';
import CustomTemplates from './CustomTemplates';
import ZoomPreview from './ZoomPreview';
import useImageText from './useImageText';
import WorkspaceErrorBoundary from './WorkspaceErrorBoundary';
import { LandingHero, LandingDetails, SiteHeader, SiteFooter } from './Landing';
import './style.css';
import './landing.css';

const initial: Settings = { text: 'DRAFT', color: '#64746c', opacity: .2, font_size: 60, rotation: 45, position: 'center', template_id: 'draft', layer: 'under_content', page_scope: 'all', pages: [], schema_version: 2 };
const templates: { id: Settings['template_id']; label: string; text: string; color: string; rotation: number; position: Settings['position']; size: number }[] = [
  { id: 'draft', label: 'Draft', text: 'DRAFT', color: '#64746c', rotation: 45, position: 'center', size: 60 },
  { id: 'confidential', label: 'Confidential', text: 'CONFIDENTIAL', color: '#b35a50', rotation: 45, position: 'center', size: 48 },
  { id: 'sample', label: 'Sample', text: 'SAMPLE', color: '#667a9b', rotation: 0, position: 'center', size: 64 },
  { id: 'copyright', label: 'Copyright', text: '(c) Your Studio 2026', color: '#64746c', rotation: 0, position: 'bottom', size: 18 },
  { id: 'personalized', label: 'Personal copy', text: 'Prepared for Alex Morgan', color: '#64746c', rotation: 0, position: 'bottom', size: 20 },
];
const plural = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`;
const states: Record<string, string> = { QUEUED: 'Waiting for a worker', PROCESSING: 'Applying your watermark', GENERATING_PREVIEW: 'Preparing your comparison', COMPLETED: 'Your document is ready', COMPLETED_WITH_PREVIEW_ERROR: 'Your PDF is ready; preview unavailable', FAILED: 'We could not finish this document' };

function App() {
  const [saved] = useState(readWorkspace);
  const [draftSettings, setSettings] = useState<Settings>({ ...initial, ...saved?.settings, layer: saved?.document.source_type === 'png' || saved?.document.source_type === 'jpeg' ? 'under_image' : 'under_content' });
  const [document, setDocument] = useState<DocumentInfo | null>(saved?.document || null);
  const [job, setJob] = useState<Job | null>(saved?.job || null);
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [downloading, setDownloading] = useState(false);
  const [screen, setScreen] = useState<'upload' | 'customize' | 'result'>(() => window.location.hash === '#upload' ? 'upload' : window.location.hash === '#result' ? 'result' : 'customize');
  const showUpload = screen === 'upload';
  const settings = screen === 'result' && job ? job.settings : draftSettings;
  const navigationReady = useRef(false);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState('');
  const [dragging, setDragging] = useState(false);
  const [page, setPage] = useState(saved?.page || 0);
  const imageText = useImageText(document, connected, page);
  const [showRegions, setShowRegions] = useState(false);
  const [view, setView] = useState<'result' | 'compare'>(saved?.view || 'result');
  const input = useRef<HTMLInputElement>(null);
  const pendingRequest = useRef<{ signature: string; id: string } | null>(saved?.pendingRequest || null);
  const processing = !!job && ['QUEUED', 'PROCESSING', 'GENERATING_PREVIEW'].includes(job.status);
  const finished = screen === 'result' && !!job && ['COMPLETED', 'COMPLETED_WITH_PREVIEW_ERROR'].includes(job.status);
  const disabled = busy || processing || !connected;

  useEffect(() => {
    // Give restored workspaces an upload entry without trapping Back navigation.
    if (!navigationReady.current) {
      navigationReady.current = true;
      if (saved?.document && !window.location.hash) {
        window.history.replaceState(null, '', '#upload');
        window.history.pushState({ cleardocStep: 'customize' }, '', '#studio');
      }
      if (saved?.job && ['COMPLETED', 'COMPLETED_WITH_PREVIEW_ERROR'].includes(saved.job.status) && window.location.hash === '#studio' && !window.history.state?.cleardocStep) {
        window.history.replaceState({ cleardocStep: 'customize' }, '', '#studio');
        window.history.pushState({ cleardocResult: true, cleardocStep: 'result' }, '', '#result');
        setScreen('result');
      }
    }
    const syncNavigation = () => {
      if (window.location.hash === '#upload') setScreen('upload');
      else if (window.location.hash === '#studio') setScreen('customize');
      else if (window.location.hash === '#result') setScreen('result');
    };
    window.addEventListener('hashchange', syncNavigation);
    window.addEventListener('popstate', syncNavigation);
    return () => {
      window.removeEventListener('hashchange', syncNavigation);
      window.removeEventListener('popstate', syncNavigation);
    };
  }, [saved]);

  function navigateToUpload() {
    if (window.location.hash !== '#upload') window.history.pushState(null, '', '#upload');
    setScreen('upload'); setError('');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function moveWatermark(x: number, y: number) {
    setSettings(previous => ({ ...previous, position: 'custom', position_x: x, position_y: y }));
  }

  function navigateToStudio() {
    if (window.location.hash !== '#studio') window.history.pushState({ cleardocStep: 'customize' }, '', '#studio');
    setScreen('customize');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function navigateToResult() {
    if (window.location.hash !== '#result') window.history.pushState({ cleardocResult: true, cleardocStep: 'result' }, '', '#result');
    setScreen('result');
  }

  function editAgain() {
    if (window.history.state?.cleardocResult) window.history.back();
    else navigateToStudio();
  }

  const opacityPercent = Math.round(settings.opacity * 100);
  const opacityLevel = opacityPercent <= 20
    ? { tone: 'faint', label: 'Faint' }
    : opacityPercent <= 60
      ? { tone: 'visible', label: 'Visible' }
      : { tone: 'bold', label: 'Bold' };

  useEffect(() => {
    let cancelled = false;
    async function restore() {
      try {
        await api('/api/session');
        if (saved) {
          await api<DocumentInfo>(`/api/documents/${saved.document.id}`);
          if (saved.job) {
            const fresh = await api<Job>(`/api/jobs/${saved.job.id}`);
            if (!cancelled) {
              setJob(fresh);
            }
          }
        }
        if (!cancelled) setConnected(true);
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError && [401, 403, 404, 410].includes(e.status)) {
          saveWorkspace(null); setDocument(null); setJob(null);
          setPage(0); pendingRequest.current = null;
          setError('Your saved file has expired or is no longer available in this session. Please upload it again.');
          setConnected(true);
        } else setError('Could not reconnect to your workspace. Your saved work is kept; reload to retry.');
      }
    }
    void restore();
    return () => { cancelled = true; };
  }, [saved]);

  useEffect(() => {
    if (!connected) return;
    const stored = saveWorkspace(document ? { version: 2, document, settings: draftSettings, job, page, view, pendingRequest: pendingRequest.current } : null);
    if (!stored) setError('Browser storage is unavailable. Keep this tab open until you download your result; changes may not survive a reload.');
  }, [connected, document, draftSettings, job, page, view, busy]);

  useEffect(() => {
    if (!connected || !job?.id || !processing) return;
    let cancelled = false;
    let timeout: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await api<Job>(`/api/jobs/${job.id}`);
        if (!cancelled) {
          setJob(next); setError('');
        }
      } catch (e) {
        if (!cancelled) setError(`${(e as Error).message} Your job continues in the background.`);
      }
      if (!cancelled) timeout = setTimeout(poll, 1600);
    };
    void poll();
    return () => { cancelled = true; clearTimeout(timeout); };
  }, [job?.id, processing, connected]);

  async function upload(file?: File) {
    if (!file || disabled) return;
    if (!/\.(pdf|png|jpe?g)$/i.test(file.name)) { setError('Please choose a PDF, PNG, or JPEG file.'); return; }
    if (file.size > 20 * 1024 * 1024) { setError('Please choose a file smaller than 20 MB.'); return; }
    setBusy(true); setError('');
    try {
      await api('/api/session'); setConnected(true);
      const data = new FormData(); data.append('file', file);
      const next = await api<DocumentInfo>('/api/documents', { method: 'POST', body: data });
      setDocument(next); setJob(null); setPage(0); setZoom(100); pendingRequest.current = null;
      setSettings(previous => ({ ...previous, page_scope: 'all', pages: [], layer: next.source_type === 'png' || next.source_type === 'jpeg' ? 'under_image' : 'under_content' }));
      setView('result');
      if (!document) window.history.replaceState(null, '', '#upload');
      navigateToStudio();
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); if (input.current) input.current.value = ''; }
  }

  async function sample() {
    try {
      const response = await fetch('/api/sample');
      if (!response.ok) throw new Error('The sample is unavailable. Please try again.');
      await upload(new File([await response.blob()], 'studio-north-proposal.pdf', { type: 'application/pdf' }));
    } catch (e) { setError((e as Error).message); }
  }

  async function process() {
    if (!document || disabled || (imageText.required && !imageText.url)) return;
    setBusy(true); setError('');
    const requestSettings = { ...settings, layer: document.source_type === 'png' || document.source_type === 'jpeg' ? 'under_image' : 'under_content', pages: settings.page_scope === 'current' ? [page + 1] : settings.page_scope === 'all' ? [] : settings.pages };
    const signature = JSON.stringify({ document: document.id, operation: 'add', settings: requestSettings });
    if (job?.status === 'FAILED') pendingRequest.current = null;
    if (pendingRequest.current?.signature !== signature) pendingRequest.current = { signature, id: crypto.randomUUID() };
    try {
      const next = await api<{ id: string; status: string }>('/api/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
        document_id: document.id, request_id: pendingRequest.current.id, operation: 'add', settings: requestSettings,
      }) });
      const accepted = await api<Job>(`/api/jobs/${next.id}`);
      setJob(accepted);
      navigateToResult();
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function download() {
    if (!job || downloading) return;
    setDownloading(true); setError('');
    try {
      const fresh = await api<Job>(`/api/jobs/${job.id}`);
      if (!fresh.download_url) throw new Error('Your PDF is not ready to download. Please try again.');
      const response = await fetch(fresh.download_url, { credentials: 'same-origin' });
      if (!response.ok) throw new Error('Could not download your PDF. Please try again.');
      const url = URL.createObjectURL(await response.blob());
      const link = window.document.createElement('a');
      link.href = url;
      link.download = `${document?.filename.replace(/\.[^.]+$/, '') || 'cleardoc'}-watermarked.pdf`;
      window.document.body.appendChild(link);
      link.click(); link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) { setError((e as Error).message); }
    finally { setDownloading(false); }
  }

  function update<K extends keyof Settings>(key: K, value: Settings[K]) {
    setSettings((previous) => ({ ...previous, [key]: value }));
  }

  return <div className="app-shell notranslate" id="top" translate="no">
    <SiteHeader editing={!!document && !showUpload} />
    <input ref={input} type="file" accept="application/pdf,image/png,image/jpeg,.pdf,.png,.jpg,.jpeg" className="sr-only" aria-label="Upload PDF or image" onChange={(event) => void upload(event.target.files?.[0])} disabled={disabled} />

    <main className={document && !showUpload ? 'editor-main' : 'landing-main'}>
      {error && <div className="error-banner" role="alert"><span>{error}</span><button aria-label="Dismiss error" onClick={() => setError('')}><X size={17} /></button></div>}
      {!document || showUpload ? <>{document && <div className="workspace-return"><button className="secondary-button" onClick={navigateToStudio}>Return to current document</button></div>}<LandingHero busy={disabled} dragging={dragging} choose={() => input.current?.click()} sample={() => void sample()} drag={setDragging} drop={file => void upload(file)} /></> : <div id="studio">
      <p className="control-note">Use your browser Back and Forward buttons to move between upload, customization, and results.</p>
      <div className="intro"><div><div className="eyebrow"><span /> YOUR FILE. YOUR NEXT MOVE.</div><h1>Make your watermark yours.</h1><p>Add text or your own logo, choose the position and pages, then export a watermarked PDF.</p></div></div>

      <div className="steps" aria-label="Workflow"><span className={document ? 'step done' : 'step active'}><b>{document ? <Check size={13} /> : '1'}</b>Upload document</span><i /><span className={screen === 'customize' ? 'step active' : 'step'}><b>2</b>Customize watermark</span><i /><span className={screen === 'result' ? 'step active' : 'step'}><b>3</b>Preview & download</span></div>


      <div className="studio-grid">
        <aside className="controls">
          <section className="upload-section"><div className="section-heading"><h2>01 <span>Your document</span></h2><span className="tiny-pill">{(document.source_type || 'pdf').toUpperCase()} → PDF</span></div>
            <button className={`dropzone ${dragging ? 'dragging' : ''} ${document ? 'has-file' : ''}`} disabled={disabled}
              onDragOver={(event) => { event.preventDefault(); if (!disabled) setDragging(true); }} onDragLeave={() => setDragging(false)}
              onDrop={(event) => { event.preventDefault(); setDragging(false); void upload(event.dataTransfer.files[0]); }} onClick={() => input.current?.click()}>
              <span className="upload-icon">{busy ? <LoaderCircle className="spin" size={23} /> : document ? <FileText size={23} /> : <Upload size={23} />}</span>
              <strong>{document ? document.filename : 'Drop your document here'}</strong>
              <span>{document ? `${document.page_count} ${document.page_count === 1 ? 'page' : 'pages'} · ${(document.byte_size / 1024).toFixed(0)} KB · Click to replace` : <>or <u>browse files</u> to get started</>}</span>
              {!document && <small>PDF up to 20 MB · Maximum 50 pages</small>}
            </button>
            {!document && <button className="sample-link" onClick={() => void sample()} disabled={disabled}>Just exploring? Try a sample <ArrowRight size={13} /></button>}
          </section>

          <section><div className="section-heading"><h2>02 <span>Choose a template</span></h2><Sparkles size={16} /></div><p className="section-caption">A starting point. Make it your own.</p>
            <div className="template-grid">{templates.map((template) => <button key={template.id} disabled={disabled || finished} className={`template ${settings.template_id === template.id ? 'selected' : ''}`} onClick={() => setSettings({ ...settings, kind: 'text', image_document_id: null, template_id: template.id, text: template.text, color: template.color, rotation: template.rotation, position: template.position, font_size: template.size })}>
              <div className={`template-paper template-${template.id}`}><i /><i /><i /><i /><span style={{ color: template.color }}>{template.id === 'copyright' ? '(c) YOUR STUDIO' : template.id === 'personalized' ? 'PREPARED FOR YOU' : template.text}</span></div>
              <div className="template-label">{template.label}{settings.template_id === template.id && <Check size={13} />}</div>
            </button>)}</div>
          <CustomTemplates settings={settings} disabled={disabled || finished} onSelect={next => setSettings({ ...next, layer: settings.layer, page_scope: settings.page_scope, pages: settings.pages })} />
          </section>

          <section><div className="section-heading"><h2>03 <span>The finishing touches</span></h2><SlidersHorizontal size={16} /></div>
            <fieldset disabled={disabled || finished}>
              <label className="field-label" htmlFor="watermark-text">{settings.kind === 'image_text' ? 'Image caption' : 'Watermark text'} <span>{settings.text.length}/60</span></label>
              <input disabled={settings.kind === 'image'} id="watermark-text" maxLength={60} value={settings.text} onChange={(event) => update('text', event.target.value)} placeholder="Your watermark" />
              <div className="dual-fields"><div><label className="field-label" htmlFor="color">Color</label><label className="color-field"><input disabled={settings.kind === 'image'} id="color" type="color" value={settings.color} onChange={(event) => update('color', event.target.value)} /><span>{settings.color.toUpperCase()}</span></label></div><div><label className="field-label" htmlFor="font-size">Size <span>pt</span></label><input disabled={settings.kind === 'image'} id="font-size" type="number" min={12} max={120} value={settings.font_size} onChange={(event) => update('font_size', Number(event.target.value))} /></div></div>
              {settings.kind && settings.kind !== 'text' && <><label className="field-label" htmlFor="image-width">Image width <span>{settings.image_width || 160} pt</span></label><input id="image-width" type="range" min={24} max={400} value={settings.image_width || 160} onChange={event => update('image_width', Number(event.target.value))} /></>}
              <label className="field-label" htmlFor="opacity">Opacity <span>{Math.round(settings.opacity * 100)}%</span></label>
              <div className="opacity-control">
                <input id="opacity" type="range" min={0} max={100} step={1} aria-valuetext={`${Math.round(settings.opacity * 100)} percent opacity`} aria-describedby="opacity-help" value={settings.opacity * 100} onChange={(event) => update('opacity', Number(event.target.value) / 100)} />
                <div id="opacity-help" className={`opacity-feedback opacity-${opacityLevel.tone}`} role="status" aria-live="polite" aria-atomic="true">
                  <span className="opacity-level">{opacityLevel.label}</span>
                  <p>Text and artwork are placed above the watermark.</p>
                </div>
              </div>
              <label className="field-label" htmlFor="rotation">Rotation <span>{settings.rotation}°</span></label><input id="rotation" type="range" min={-90} max={90} value={settings.rotation} onChange={(event) => update('rotation', Number(event.target.value))} />
              <p className="control-note">Drag the outlined watermark on the preview. The same relative position applies to each selected page.</p>
              {settings.position === "custom" && <div className="dual-fields"><div><label className="field-label" htmlFor="position-x">Horizontal %</label><input id="position-x" type="number" min={0} max={100} step={1} value={settings.position_x ?? 50} onChange={event => moveWatermark(Math.max(0, Math.min(100, Number(event.target.value))), settings.position_y ?? 50)} /></div><div><label className="field-label" htmlFor="position-y">Vertical %</label><input id="position-y" type="number" min={0} max={100} step={1} value={settings.position_y ?? 50} onChange={event => moveWatermark(settings.position_x ?? 50, Math.max(0, Math.min(100, Number(event.target.value))))} /></div></div>}
              <p className="control-note">The watermark stays whole underneath text and artwork. Opaque colored boxes and images can hide it. PDF page backgrounds are separated only when safely recognized; scan and image foreground separation is approximate and requires a plain background.</p>
              <div className="page-selection"><h3>Apply watermark to</h3>
                <label><input type="radio" name="page-scope" checked={settings.page_scope === 'all'} onChange={() => setSettings(previous => ({ ...previous, page_scope: 'all', pages: [] }))} />All pages</label>
                <label><input type="radio" name="page-scope" checked={settings.page_scope === 'current'} onChange={() => setSettings(previous => ({ ...previous, page_scope: 'current', pages: [] }))} />Current page ({page + 1})</label>
                <label><input type="radio" name="page-scope" checked={settings.page_scope === 'selected'} onChange={() => setSettings(previous => ({ ...previous, page_scope: 'selected', pages: [page + 1] }))} />Selected pages</label>
                {settings.page_scope === 'selected' && <><p className="control-note">Tick the pages to watermark. Other pages stay unchanged.</p><div className="page-checkboxes">{Array.from({ length: document.page_count }, (_, index) => index + 1).map(number => <label key={number}><input type="checkbox" checked={settings.pages.includes(number)} onChange={event => update('pages', event.target.checked ? [...settings.pages, number].sort((a, b) => a - b) : settings.pages.filter(value => value !== number))} />Page {number}</label>)}</div>{!settings.pages.length && <p className="control-note" role="status">Select at least one page to continue.</p>}</>}
              </div>
            </fieldset>
          </section>
        </aside>

        <section className="preview-panel">
          <div className="preview-toolbar"><div><span className="live-dot" /><strong>{finished ? 'Your finished document' : 'Document preview'}</strong><span className="preview-tag">{finished ? 'PROCESSED FILE' : 'LIVE DRAFT'}</span></div>{screen === 'result' && job?.preview_ready && <div className="view-toggle"><button className={view === 'result' ? 'active' : ''} onClick={() => setView('result')}>Result</button><button className={view === 'compare' ? 'active' : ''} onClick={() => setView('compare')}>Compare</button></div>}</div>

          {imageText.required && screen === 'customize' && <div className="image-text-status" role="status">
            {imageText.pending ? 'Detecting text, framed tables and figures. Your preview will appear shortly...' : imageText.error ? <>{imageText.error} <button type="button" onClick={imageText.retry}>Retry layer preparation</button></> : imageText.layout ? <>
              Detected {plural(imageText.layout.counts.text ?? 0, 'text line')}, {plural(imageText.layout.counts.table ?? 0, 'framed table')}, {plural(imageText.layout.counts.figure ?? 0, 'figure')} and {plural(imageText.layout.counts.panel ?? 0, 'colour panel')} on this page. They stay above the watermark; each panel keeps its text and images together.
              <button type="button" aria-pressed={showRegions} onClick={() => setShowRegions(value => !value)}>{showRegions ? 'Hide detected regions' : 'Show detected regions'}</button>
            </> : 'Content layers ready. Opaque artwork covers the watermark naturally.'}
          </div>}
          <ZoomPreview zoom={zoom} onZoom={setZoom} comparison={!!(view === 'compare' && screen === 'result' && job?.preview_ready)}>
            {screen === 'result' && job?.preview_ready ? <>
              {view === 'compare' && <div className="result-page"><span className="page-label">ORIGINAL</span><img src={`/api/jobs/${job.id}/preview/original/${page}`} alt={`Original document page ${page + 1}`} /></div>}
              <div className="result-page"><span className="page-label">WATERMARKED</span><img src={`/api/jobs/${job.id}/preview/result/${page}`} alt={`Processed document page ${page + 1}`} /></div>
            </> : <div className="editing-page"><PdfPage imageTextUrl={imageText.url} backingColor={imageText.layout?.paper} regions={showRegions && screen === 'customize' ? imageText.layout?.regions : undefined} zoom={zoom} url={`/api/documents/${document.id}/original`} page={page} sourceType={document.source_type || 'pdf'} settings={processing && job ? job.settings : settings} currentPage={page + 1} onMove={!disabled && screen === 'customize' ? moveWatermark : undefined} /></div>}
          </ZoomPreview>

          <div className="preview-footer"><span>{finished && screen === 'result' && job?.preview_ready ? 'Preview generated from your actual result.' : 'Layout preview is approximate. Check the processed result before sharing.'}</span><div className="page-controls"><button aria-label="Previous page" disabled={page === 0} onClick={() => setPage(page - 1)}><ChevronLeft size={16} /></button><span>{page + 1} / {document?.page_count || 1}</span><button aria-label="Next page" disabled={page + 1 >= (document?.page_count || 1)} onClick={() => setPage(page + 1)}><ChevronRight size={16} /></button></div></div>

          <div className="action-bar"><div className="action-copy">{processing ? <LoaderCircle className="spin" size={21} /> : finished ? <Check size={23} /> : <ShieldCheck size={23} />}<div><strong>{screen === 'result' && job ? states[job.status] || job.status : 'A fresh copy. Your original stays intact.'}</strong><span>{(screen === 'result' ? job?.error : null) || (finished ? 'Download link valid for 15 minutes. Files retained for 24 hours.' : settings.page_scope === 'all' ? 'All pages · PDF output' : settings.page_scope === 'current' ? `Page ${page + 1} · PDF output` : `${settings.pages.length} selected pages · PDF output`)}</span></div></div>
            {finished ? <div className="result-actions"><button className="secondary-button" onClick={editAgain}><span>Edit again</span></button><button className="secondary-button" disabled={downloading} onClick={navigateToUpload}><span>Use another file</span></button><button className="primary-button" disabled={downloading} onClick={() => void download()}><ArrowDownToLine size={17} /><span>{downloading ? "Downloading..." : "Download PDF"}</span></button></div> : <div className="result-actions"><button className="secondary-button" disabled={busy || downloading} onClick={navigateToUpload}><span>Use another file</span></button><button className="primary-button" disabled={!document || disabled || (imageText.required && !imageText.url) || (!settings.text.trim() || (settings.page_scope === 'selected' && !settings.pages.length)) || !connected} onClick={() => void process()}>{disabled ? <LoaderCircle className="spin" size={17} /> : <Stamp size={17} />}<span>{processing ? 'Processing...' : busy ? 'Please wait...' : job?.status === 'FAILED' ? 'Try again' : 'Apply watermark'}</span>{!disabled && <ArrowRight size={17} />}</button></div>}
          </div>
        </section>
      </div>

      <div className="bottom-notes"><span><LockKeyhole size={14} /> Private to your browser session</span><span><FileText size={14} /> Original files preserved</span><span><Check size={14} /> Files expire after 24 hours</span></div>
      </div>}
      <LandingDetails />
    </main>
    <SiteFooter />
  </div>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><WorkspaceErrorBoundary><App /></WorkspaceErrorBoundary></React.StrictMode>);
