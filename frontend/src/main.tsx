import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowDownToLine, ArrowRight, Check, ChevronLeft, ChevronRight, FileText, LoaderCircle, LockKeyhole, ShieldCheck, Stamp, Upload, X } from 'lucide-react';
import { api, ApiError, type DocumentInfo, type Job, type Settings } from './api';
import { readWorkspace, saveWorkspace } from './workspace';
import PdfPage from './PdfPage';
import WatermarkControls from './WatermarkControls';
import TemplateLibrary from './TemplateLibrary';
import { requestSettings, settingsProblem, upgradeSettings } from './watermark';
import { DOCUMENT_ACCEPT, extension, isSupportedUpload } from './formats';
import ZoomPreview from './ZoomPreview';
import useImageText from './useImageText';
import WorkspaceErrorBoundary from './WorkspaceErrorBoundary';
import { LandingHero, LandingDetails, SiteHeader, SiteFooter } from './Landing';
import '@fontsource/noto-sans/400.css';
import '@fontsource/noto-sans/400-italic.css';
import './style.css';
import './landing.css';

const initial: Settings = { kind: 'text', text: 'DRAFT', color: '#64746c', opacity: .2, font_size: 60, rotation: 45, position: 'center', template_id: 'draft', layer: 'under_content', page_scope: 'all', pages: [], note: null, schema_version: 3 };
const plural = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`;
const states: Record<string, string> = { QUEUED: 'Waiting for a worker', PROCESSING: 'Applying your watermark', GENERATING_PREVIEW: 'Preparing your comparison', COMPLETED: 'Your document is ready', COMPLETED_WITH_PREVIEW_ERROR: 'Your PDF is ready; preview unavailable', FAILED: 'We could not finish this document' };

function App() {
  const [saved] = useState(readWorkspace);
  const [draftSettings, setSettings] = useState<Settings>(() => upgradeSettings({ ...initial, ...saved?.settings, layer: saved?.document.source_type === 'png' || saved?.document.source_type === 'jpeg' ? 'under_image' : 'under_content' }));
  const [document, setDocument] = useState<DocumentInfo | null>(saved?.document || null);
  const [job, setJob] = useState<Job | null>(saved?.job || null);
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [pageAspect, setPageAspect] = useState(842 / 595);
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
  const [imageExpires, setImageExpires] = useState<string>();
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
    if (!isSupportedUpload(file.name)) { setError('Choose a PDF or an image: PNG, JPEG, WebP, AVIF, HEIC, GIF, BMP or TIFF.'); return; }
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
    if (settingsProblem(settings)) { setError(settingsProblem(settings)); setBusy(false); return; }
    const submitted = requestSettings(settings, document.source_type === 'png' || document.source_type === 'jpeg' ? 'under_image' : 'under_content', page + 1);
    const signature = JSON.stringify({ document: document.id, operation: 'add', settings: submitted });
    if (job?.status === 'FAILED') pendingRequest.current = null;
    if (pendingRequest.current?.signature !== signature) pendingRequest.current = { signature, id: crypto.randomUUID() };
    try {
      const next = await api<{ id: string; status: string }>('/api/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
        document_id: document.id, request_id: pendingRequest.current.id, operation: 'add', settings: submitted,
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

  return <div className="app-shell notranslate" id="top" translate="no">
    <SiteHeader editing={!!document && !showUpload} />
    <input ref={input} type="file" accept={DOCUMENT_ACCEPT} className="sr-only" aria-label="Upload PDF or image" onChange={(event) => void upload(event.target.files?.[0])} disabled={disabled} />

    <main className={document && !showUpload ? 'editor-main' : 'landing-main'}>
      {error && <div className="error-banner" role="alert"><span>{error}</span><button aria-label="Dismiss error" onClick={() => setError('')}><X size={17} /></button></div>}
      {!document || showUpload ? <>{document && <div className="workspace-return"><button className="secondary-button" onClick={navigateToStudio}>Return to current document</button></div>}<LandingHero busy={disabled} dragging={dragging} choose={() => input.current?.click()} sample={() => void sample()} drag={setDragging} drop={file => void upload(file)} /></> : <div id="studio">
      <p className="control-note">Use your browser Back and Forward buttons to move between upload, customization, and results.</p>
      <div className="intro"><div><div className="eyebrow"><span /> YOUR FILE. YOUR NEXT MOVE.</div><h1>Make your watermark yours.</h1><p>Add text or your own logo, an optional note line, choose the position and pages, then export a watermarked PDF.</p></div></div>

      <div className="steps" aria-label="Workflow"><span className={document ? 'step done' : 'step active'}><b>{document ? <Check size={13} /> : '1'}</b>Upload document</span><i /><span className={screen === 'customize' ? 'step active' : 'step'}><b>2</b>Customize watermark</span><i /><span className={screen === 'result' ? 'step active' : 'step'}><b>3</b>Preview & download</span></div>


      <div className="studio-grid">
        <aside className="controls">
          <section className="upload-section"><div className="section-heading"><h2>01 <span>Your document</span></h2><span className="tiny-pill">{(extension(document.filename) || document.source_type || 'pdf').toUpperCase()} → PDF</span></div>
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

          <WatermarkControls settings={settings} disabled={disabled || finished} pageCount={document.page_count} page={page}
            onChange={setSettings} onMove={moveWatermark} onImageUploaded={setImageExpires} />
          <TemplateLibrary settings={settings} disabled={disabled || finished} imageExpires={imageExpires}
            onApply={next => setSettings(previous => ({ ...next, layer: previous.layer, page_scope: previous.page_scope, pages: previous.pages }))} />
        </aside>

        <section className="preview-panel">
          <div className="preview-toolbar"><div><span className="live-dot" /><strong>{finished ? 'Your finished document' : 'Document preview'}</strong><span className="preview-tag">{finished ? 'PROCESSED FILE' : 'LIVE DRAFT'}</span></div>{screen === 'result' && job?.preview_ready && <div className="view-toggle"><button className={view === 'result' ? 'active' : ''} onClick={() => setView('result')}>Result</button><button className={view === 'compare' ? 'active' : ''} onClick={() => setView('compare')}>Compare</button></div>}</div>

          {imageText.required && screen === 'customize' && <div className="image-text-status" role="status">
            {imageText.pending ? 'Detecting text, framed tables and figures. Your preview will appear shortly...' : imageText.error ? <>{imageText.error} <button type="button" onClick={imageText.retry}>Retry layer preparation</button></> : imageText.layout ? <>
              Detected {plural(imageText.layout.counts.text ?? 0, 'text line')}, {plural(imageText.layout.counts.table ?? 0, 'framed table')}, {plural(imageText.layout.counts.figure ?? 0, 'figure')} and {plural(imageText.layout.counts.panel ?? 0, 'colour panel')} on this page. They stay above the watermark; each panel keeps its text and images together.
              <button type="button" aria-pressed={showRegions} onClick={() => setShowRegions(value => !value)}>{showRegions ? 'Hide detected regions' : 'Show detected regions'}</button>
            </> : 'Content layers ready. Opaque artwork covers the watermark naturally.'}
          </div>}
          <ZoomPreview zoom={zoom} onZoom={setZoom} aspect={pageAspect} comparison={!!(view === 'compare' && screen === 'result' && job?.preview_ready)}>
            {screen === 'result' && job?.preview_ready ? <>
              {view === 'compare' && <div className="result-page"><span className="page-label">ORIGINAL</span><img src={`/api/jobs/${job.id}/preview/original/${page}`} alt={`Original document page ${page + 1}`} /></div>}
              <div className="result-page"><span className="page-label">WATERMARKED</span><img src={`/api/jobs/${job.id}/preview/result/${page}`} alt={`Processed document page ${page + 1}`} /></div>
            </> : <div className="editing-page"><PdfPage imageTextUrl={imageText.url} backingColor={imageText.layout?.paper} regions={showRegions && screen === 'customize' ? imageText.layout?.regions : undefined} zoom={zoom} url={`/api/documents/${document.id}/original`} page={page} sourceType={document.source_type || 'pdf'} settings={processing && job ? job.settings : settings} currentPage={page + 1} onMove={!disabled && screen === 'customize' ? moveWatermark : undefined} onSize={size => setPageAspect(size.height / size.width)} /></div>}
          </ZoomPreview>

          <div className="preview-footer"><span>{finished && screen === 'result' && job?.preview_ready ? 'Preview generated from your actual result.' : 'Layout preview is approximate. Check the processed result before sharing.'}</span><div className="page-controls"><button aria-label="Previous page" disabled={page === 0} onClick={() => setPage(page - 1)}><ChevronLeft size={16} /></button><span>{page + 1} / {document?.page_count || 1}</span><button aria-label="Next page" disabled={page + 1 >= (document?.page_count || 1)} onClick={() => setPage(page + 1)}><ChevronRight size={16} /></button></div></div>

          <div className="action-bar"><div className="action-copy">{processing ? <LoaderCircle className="spin" size={21} /> : finished ? <Check size={23} /> : <ShieldCheck size={23} />}<div><strong>{screen === 'result' && job ? states[job.status] || job.status : 'A fresh copy. Your original stays intact.'}</strong><span>{(screen === 'result' ? job?.error : null) || (finished ? 'Download link valid for 15 minutes. Files retained for 24 hours.' : settings.page_scope === 'all' ? 'All pages · PDF output' : settings.page_scope === 'current' ? `Page ${page + 1} · PDF output` : `${settings.pages.length} selected pages · PDF output`)}</span></div></div>
            {finished ? <div className="result-actions"><button className="secondary-button" onClick={editAgain}><span>Edit again</span></button><button className="secondary-button" disabled={downloading} onClick={navigateToUpload}><span>Use another file</span></button><button className="primary-button" disabled={downloading} onClick={() => void download()}><ArrowDownToLine size={17} /><span>{downloading ? "Downloading..." : "Download PDF"}</span></button></div> : <div className="result-actions"><button className="secondary-button" disabled={busy || downloading} onClick={navigateToUpload}><span>Use another file</span></button><button className="primary-button" disabled={!document || disabled || (imageText.required && !imageText.url) || !!settingsProblem(settings) || !connected} title={settingsProblem(settings) || undefined} onClick={() => void process()}>{disabled ? <LoaderCircle className="spin" size={17} /> : <Stamp size={17} />}<span>{processing ? 'Processing...' : busy ? 'Please wait...' : job?.status === 'FAILED' ? 'Try again' : 'Apply watermark'}</span>{!disabled && <ArrowRight size={17} />}</button></div>}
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
