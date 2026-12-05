import { useEffect, useId, useMemo, useRef, useState } from 'react';
import * as pdfjs from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import type { LayoutRegion, Settings } from './api';
import { FONT_FAMILY, LINE_HEIGHT, MARGIN, fitScale, noteSize, placementCentre, rotatedBox } from './watermark';

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export default function PdfPage({ url, page, settings, sourceType = 'pdf', imageTextUrl, backingColor, regions, zoom = 100, currentPage = page + 1, onMove, onSize }: { url: string; page: number; zoom?: number; imageTextUrl?: string; backingColor?: string; regions?: LayoutRegion[]; settings?: Settings; sourceType?: 'pdf' | 'png' | 'jpeg'; currentPage?: number; onMove?: (x: number, y: number) => void; onSize?: (size: { width: number; height: number }) => void }) {
  const backingFilter = `paper-backing-${useId().replace(/:/g, '')}`;
  const [renderZoom, setRenderZoom] = useState(zoom);
  useEffect(() => {
    // Resize immediately; redraw the PDF after the slider settles.
    const timer = window.setTimeout(() => setRenderZoom(zoom), 120);
    return () => window.clearTimeout(timer);
  }, [zoom]);
  const sheet = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [maskLoaded, setMaskLoaded] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [dimensions, setDimensions] = useState({ width: 595, height: 842 });
  useEffect(() => { onSize?.(dimensions); }, [dimensions.width, dimensions.height]);
  const sourceImage = useRef<HTMLImageElement>(null);
  function imageLoaded(image: HTMLImageElement) {
    const fit = image.naturalHeight >= image.naturalWidth ? Math.min(595 / image.naturalWidth, 842 / image.naturalHeight) : Math.min(842 / image.naturalWidth, 595 / image.naturalHeight);
    setDimensions({ width: Math.max(50, image.naturalWidth * fit), height: Math.max(50, image.naturalHeight * fit) }); setLoading(false);
  }
  useEffect(() => {
    // Images scale with CSS, so zooming must not reset their loaded state:
    // the <img> keeps its src and would never fire onLoad again.
    if (sourceType === 'pdf') return;
    setError('');
    const image = sourceImage.current;
    if (image?.complete && image.naturalWidth) imageLoaded(image); else setLoading(true);
  }, [url, sourceType]);
  useEffect(() => {
    if (sourceType !== 'pdf') return;
    let cancelled = false;
    let render: ReturnType<pdfjs.PDFPageProxy['render']> | undefined;
    const task = pdfjs.getDocument({ url, withCredentials: true });
    setLoading(true); setError('');
    (async () => {
      try {
        const document = await task.promise;
        const current = await document.getPage(page + 1);
        if (cancelled || !canvas.current) return;
        const viewport = current.getViewport({ scale: 1 });
        setDimensions({ width: viewport.width, height: viewport.height });
        const scaled = current.getViewport({ scale: Math.min(1.6 * renderZoom / 100, 2800 / viewport.width, Math.sqrt(6_000_000 / (viewport.width * viewport.height))) });
        canvas.current.width = scaled.width;
        canvas.current.height = scaled.height;
        const context = canvas.current.getContext('2d', { alpha: true });
        if (!context) throw new Error('Canvas is unavailable.');
        render = current.render({ canvas: canvas.current, canvasContext: context, viewport: scaled, background: 'rgba(0,0,0,0)' });
        await render.promise;
        if (!cancelled) setLoading(false);
      } catch {
        if (!cancelled) { setError('Preview could not load. You can still process your document.'); setLoading(false); }
      }
    })();
    return () => { cancelled = true; render?.cancel(); void task.destroy(); };
  }, [url, page, sourceType, renderZoom]);
  // Measure with the export's font (Noto Sans) once it has loaded, so the
  // preview box, fitting and clamping match the exported watermark.
  const [, setFontsLoaded] = useState(0);
  const sample = `${settings?.text || ''} ${settings?.note?.text || ''}`;
  useEffect(() => {
    let cancelled = false;
    void Promise.all([globalThis.document.fonts?.load(`100px ${FONT_FAMILY}`, sample), globalThis.document.fonts?.load(`italic 100px ${FONT_FAMILY}`, sample)])
      .then(() => { if (!cancelled) setFontsLoaded(count => count + 1); });
    return () => { cancelled = true; };
  }, [sample]);
  const measurer = useMemo(() => globalThis.document.createElement('canvas').getContext('2d'), []);
  const unitWidth = (text: string, italic = false) => {
    if (!measurer) return text.length * .55;
    measurer.font = `${italic ? 'italic ' : ''}100px ${FONT_FAMILY}`;
    return measurer.measureText(text).width / 100;
  };
  const imageTemplate = !!settings?.kind && settings.kind !== 'text';
  const textUnit = unitWidth(settings?.text || '');
  const width = imageTemplate ? (settings?.image_width || 160) : textUnit * (settings?.font_size || 60);
  const captionSize = Math.min(settings?.font_size || 60, width / Math.max(textUnit, 1));
  const imageHeight = width / (settings?.image_aspect_ratio || 1);
  const height = imageTemplate ? imageHeight + (settings?.kind === 'image_text' ? 8 + captionSize * LINE_HEIGHT : 0) : (settings?.font_size || 60) * LINE_HEIGHT;
  const rotated = rotatedBox(width, height, settings?.rotation || 0);
  const scale = fitScale(dimensions, rotated);
  const boxWidth = rotated.width, boxHeight = rotated.height;
  const minX = (MARGIN + boxWidth * scale / 2) / dimensions.width * 100;
  const minY = (MARGIN + boxHeight * scale / 2) / dimensions.height * 100;
  const clampX = (value: number) => Math.max(minX, Math.min(100 - minX, value));
  const clampY = (value: number) => Math.max(minY, Math.min(100 - minY, value));
  const centre = placementCentre(settings || { position: 'center' }, dimensions, { width: boxWidth * scale, height: boxHeight * scale });
  const top = centre.y / dimensions.height * 100;
  const left = centre.x / dimensions.width * 100;
  const note = settings?.note && settings.note.text.trim() ? settings.note : null;
  const noteFont = note ? noteSize(note, dimensions.width, unitWidth(note.text.trim(), true)) : 0;
  const selected = !settings || settings.page_scope === 'all' || (settings.page_scope === 'current' && !settings.pages.length) || settings.pages.includes(currentPage);
  return <div ref={sheet} className="pdf-sheet" style={{ aspectRatio: `${dimensions.width}/${dimensions.height}` }}>
    {sourceType === 'pdf' ? <canvas ref={canvas} style={{ position: 'relative', zIndex: 2 }} aria-label={`Document page ${page + 1}`} /> : <img ref={sourceImage} className="source-image" src={url} alt="Uploaded image" onLoad={event => imageLoaded(event.currentTarget)} onError={() => { setError('Image preview could not load.'); setLoading(false); }} />}
    {/* The watermark waits for the prepared foreground so it is never shown above content. */}
    {settings && selected && !loading && !error && imageTextUrl && maskLoaded === imageTextUrl && <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 3 }}><div className="watermark-overlay" style={{
      top: `${top}%`, left: `${left}%`, color: settings.color, opacity: settings.opacity, zIndex: 3, lineHeight: imageTemplate ? undefined : LINE_HEIGHT,
      fontSize: `${settings.font_size * scale / dimensions.width * 100}cqw`,
      transform: `translate(-50%, -50%) rotate(${-settings.rotation}deg)`,
      width: imageTemplate ? `${width * scale / dimensions.width * 100}cqw` : undefined,
      whiteSpace: imageTemplate ? 'normal' : undefined,
    }}>{imageTemplate ? !settings.image_document_id ? null : <><img src={`/api/documents/${settings.image_document_id}/original`} alt="Watermark artwork" style={{ display: 'block', width: '100%', height: `${imageHeight * scale / dimensions.width * 100}cqw`, objectFit: 'contain' }} />{settings.kind === 'image_text' && <span style={{ display: 'block', fontWeight: 400, textAlign: 'center', whiteSpace: 'nowrap', paddingTop: `${8 * scale / dimensions.width * 100}cqw`, fontSize: `${captionSize * scale / dimensions.width * 100}cqw`, lineHeight: LINE_HEIGHT }}>{settings.text}</span>}</> : settings.text}</div>
</div>}
    {/* The note line is printed on top of everything, as in the export. */}
    {settings && selected && note && !loading && !error && <div className="note-overlay" style={{
      left: `${MARGIN / dimensions.width * 100}%`, right: `${MARGIN / dimensions.width * 100}%`,
      [note.position]: `${MARGIN / dimensions.height * 100}%`, textAlign: note.align, color: note.color, opacity: note.opacity,
      fontSize: `${noteFont / dimensions.width * 100}cqw`, lineHeight: LINE_HEIGHT,
    }}>{note.text.trim()}</div>}
    {settings && imageTextUrl && backingColor && <>
      {/* Matted foregrounds have soft edges. As in the export, plain paper goes
          beneath the watermark under every foreground pixel, so the original
          ink below a soft edge is not shown twice. */}
      <svg width="0" height="0" aria-hidden="true" style={{ position: 'absolute' }}><filter id={backingFilter} colorInterpolationFilters="sRGB">
        <feComponentTransfer in="SourceAlpha" result="covered"><feFuncA type="linear" slope="255" /></feComponentTransfer>
        <feFlood floodColor={backingColor} /><feComposite operator="in" in2="covered" />
      </filter></svg>
      <img src={imageTextUrl} alt="" aria-hidden="true"
        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', zIndex: 2, pointerEvents: 'none', filter: `url(#${backingFilter})` }} />
    </>}
    {settings && imageTextUrl && <img
      src={imageTextUrl} alt="" aria-hidden="true" onLoad={() => setMaskLoaded(imageTextUrl)}
      onError={() => setError('Content layer preview could not load. Reload before applying.')}
      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', zIndex: 4, pointerEvents: 'none' }} />}
    {regions && !loading && !error && <div className="layout-regions" aria-hidden="true">{regions.map((region, index) => <span key={index} className={`layout-region ${region.kind}`}
      style={{ left: `${region.x0 * 100}%`, top: `${region.y0 * 100}%`, width: `${(region.x1 - region.x0) * 100}%`, height: `${(region.y1 - region.y0) * 100}%` }} />)}</div>}
    {settings && selected && onMove && !loading && !error && <button
      type="button" className="watermark-drag-handle" aria-label="Move watermark" title="Drag to move. Use arrow keys for fine adjustments."
      style={{ top: `${top}%`, left: `${left}%`, width: `${Math.max(3, boxWidth * scale / dimensions.width * 100)}%`, height: `${Math.max(3, boxHeight * scale / dimensions.height * 100)}%` }}
      onPointerDown={event => {
        if (event.button !== 0 || !sheet.current) return;
        event.preventDefault(); event.currentTarget.focus();
        const rect = sheet.current.getBoundingClientRect();
        drag.current = { x: (event.clientX - rect.left) / rect.width * 100 - left, y: (event.clientY - rect.top) / rect.height * 100 - top };
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={event => {
        if (!drag.current || !sheet.current) return;
        const rect = sheet.current.getBoundingClientRect();
        onMove(Math.round(clampX((event.clientX - rect.left) / rect.width * 100 - drag.current.x) * 100) / 100,
          Math.round(clampY((event.clientY - rect.top) / rect.height * 100 - drag.current.y) * 100) / 100);
      }}
      onPointerUp={event => { drag.current = null; if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId); }}
      onPointerCancel={() => { drag.current = null; }} onLostPointerCapture={() => { drag.current = null; }}
      onKeyDown={event => {
        if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) return;
        event.preventDefault();
        const step = event.shiftKey ? 5 : 1;
        onMove(clampX(left + (event.key === 'ArrowLeft' ? -step : event.key === 'ArrowRight' ? step : 0)),
          clampY(top + (event.key === 'ArrowUp' ? -step : event.key === 'ArrowDown' ? step : 0)));
      }}><span className="drag-grip" aria-hidden="true">✥</span></button>}
    {loading && <div className="sheet-message">Loading document...</div>}
    {error && <div className="sheet-message">{error}</div>}
  </div>;
}
