import { useEffect, useRef, useState } from 'react';
import * as pdfjs from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import type { Settings } from './api';

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export default function PdfPage({ url, page, settings, sourceType = 'pdf', imageTextUrl, zoom = 100, currentPage = page + 1, onMove }: { url: string; page: number; zoom?: number; imageTextUrl?: string; settings?: Settings; sourceType?: 'pdf' | 'png' | 'jpeg'; currentPage?: number; onMove?: (x: number, y: number) => void }) {
  const [renderZoom, setRenderZoom] = useState(zoom);
  useEffect(() => {
    // Resize immediately; redraw the PDF after the slider settles.
    const timer = window.setTimeout(() => setRenderZoom(zoom), 120);
    return () => window.clearTimeout(timer);
  }, [zoom]);
  const sheet = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const textCanvas = useRef<HTMLCanvasElement>(null);
  const [maskLoaded, setMaskLoaded] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [dimensions, setDimensions] = useState({ width: 595, height: 842 });
  useEffect(() => {

    if (sourceType !== 'pdf') { setLoading(true); setError(''); return; }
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
        render = current.render({ canvas: canvas.current, canvasContext: context, viewport: scaled, background: 'rgba(0,0,0,0)',
          operationsFilter: settings?.layer === 'protect_text' ? (index, list) => ![
            pdfjs.OPS.showText, pdfjs.OPS.showSpacedText, pdfjs.OPS.nextLineShowText,
            pdfjs.OPS.nextLineSetSpacingShowText,
          ].includes(list.fnArray[index]) : undefined,
        });
        await render.promise;
        if (cancelled || !textCanvas.current) return;
        textCanvas.current.width = scaled.width;
        textCanvas.current.height = scaled.height;
        const textContext = textCanvas.current.getContext('2d', { alpha: true });
        if (!textContext) throw new Error('Canvas is unavailable.');
        // Keep font, transform and clipping operations while omitting artwork paints.
        const artwork = new Set([pdfjs.OPS.paintImageMaskXObject, pdfjs.OPS.paintImageMaskXObjectGroup,
          pdfjs.OPS.paintImageXObject, pdfjs.OPS.paintInlineImageXObject,
          pdfjs.OPS.paintInlineImageXObjectGroup, pdfjs.OPS.paintImageXObjectRepeat,
          pdfjs.OPS.paintImageMaskXObjectRepeat, pdfjs.OPS.paintSolidColorImageMask,
          pdfjs.OPS.shadingFill]);
        render = current.render({ canvas: textCanvas.current, canvasContext: textContext,
          viewport: scaled, background: 'rgba(0,0,0,0)', annotationMode: pdfjs.AnnotationMode.DISABLE,
          operationsFilter: (index, list) => {
            const op = list.fnArray[index];
            if (artwork.has(op)) return false;
            if (op === pdfjs.OPS.constructPath) return list.argsArray[index][0] === pdfjs.OPS.endPath;
            return true;
          },
        });
        await render.promise;
        if (!cancelled) setLoading(false);
      } catch {
        if (!cancelled) { setError('Preview could not load. You can still process your document.'); setLoading(false); }
      }
    })();
    return () => { cancelled = true; render?.cancel(); void task.destroy(); };
  }, [url, page, sourceType, renderZoom, settings?.layer === 'protect_text']);
  const angle = Math.abs((settings?.rotation || 0) * Math.PI / 180);
  const imageTemplate = !!settings?.kind && settings.kind !== 'text';
  const width = imageTemplate ? (settings?.image_width || 160) : (settings?.text.length || 1) * (settings?.font_size || 60) * .55;
  const captionMeasure = globalThis.document.createElement('canvas').getContext('2d');
  if (captionMeasure) captionMeasure.font = '100px Arial';
  const captionUnitWidth = captionMeasure ? captionMeasure.measureText(settings?.text || '').width / 100 : (settings?.text.length || 1) * .55;
  const captionSize = Math.min(settings?.font_size || 60, width / Math.max(captionUnitWidth, 1));
  const imageHeight = width / (settings?.image_aspect_ratio || 1);
  const height = imageTemplate ? imageHeight + (settings?.kind === 'image_text' ? 8 + captionSize * 1.374 : 0) : (settings?.font_size || 60) * 1.374;
  const boxWidth = width * Math.cos(angle) + height * Math.sin(angle);
  const boxHeight = width * Math.sin(angle) + height * Math.cos(angle);
  const scale = Math.min(1, (dimensions.width - 48) / Math.max(boxWidth, 1), (dimensions.height - 48) / Math.max(boxHeight, 1));
  const minX = (24 + boxWidth * scale / 2) / dimensions.width * 100;
  const minY = (24 + boxHeight * scale / 2) / dimensions.height * 100;
  const clampX = (value: number) => Math.max(minX, Math.min(100 - minX, value));
  const clampY = (value: number) => Math.max(minY, Math.min(100 - minY, value));
  const top = settings?.position === 'custom' ? clampY(settings.position_y ?? 50) : settings?.position === 'top' ? (24 + boxHeight * scale / 2) / dimensions.height * 100 : settings?.position === 'bottom' ? 100 - (24 + boxHeight * scale / 2) / dimensions.height * 100 : 50;
  const left = settings?.position === 'custom' ? clampX(settings.position_x ?? 50) : settings?.position === 'left' ? (24 + boxWidth * scale / 2) / dimensions.width * 100 : settings?.position === 'right' ? 100 - (24 + boxWidth * scale / 2) / dimensions.width * 100 : 50;
  const selected = !settings || settings.page_scope === 'all' || (settings.page_scope === 'current' && !settings.pages.length) || settings.pages.includes(currentPage);
  return <div ref={sheet} className="pdf-sheet" style={{ aspectRatio: `${dimensions.width}/${dimensions.height}` }}>
    {sourceType === 'pdf' ? <canvas ref={canvas} style={{ position: 'relative', zIndex: 2 }} aria-label={`Document page ${page + 1}`} /> : <img className="source-image" src={url} alt="Uploaded image" onLoad={event => {
      const image = event.currentTarget;
      const fit = image.naturalHeight >= image.naturalWidth ? Math.min(595 / image.naturalWidth, 842 / image.naturalHeight) : Math.min(842 / image.naturalWidth, 595 / image.naturalHeight);
      setDimensions({ width: Math.max(50, image.naturalWidth * fit), height: Math.max(50, image.naturalHeight * fit) }); setLoading(false);
    }} onError={() => { setError('Image preview could not load.'); setLoading(false); }} />}
    {settings && selected && !loading && !error && (!['protect_image', 'protect_background', 'under_content', 'under_image'].includes(settings.layer) || (imageTextUrl && maskLoaded === imageTextUrl)) && <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: settings.layer === 'behind' ? 1 : 3, maskImage: settings.layer === 'protect_background' && imageTextUrl ? `url("${imageTextUrl}")` : undefined, maskSize: '100% 100%', WebkitMaskImage: settings.layer === 'protect_background' && imageTextUrl ? `url("${imageTextUrl}")` : undefined, WebkitMaskSize: '100% 100%' }}><div className="watermark-overlay" style={{
      top: `${top}%`, left: `${left}%`, color: settings.color, opacity: settings.opacity, zIndex: settings.layer === 'behind' ? 1 : 3,
      fontSize: `${settings.font_size * scale / dimensions.width * 100}cqw`,
      transform: `translate(-50%, -50%) rotate(${-settings.rotation}deg)`,
      width: imageTemplate ? `${width * scale / dimensions.width * 100}cqw` : undefined,
      whiteSpace: imageTemplate ? 'normal' : undefined,
    }}>{imageTemplate ? <><img src={`/api/documents/${settings.image_document_id}/original`} alt="Watermark artwork" style={{ display: 'block', width: '100%', height: `${imageHeight * scale / dimensions.width * 100}cqw`, objectFit: 'contain' }} />{settings.kind === 'image_text' && <span style={{ display: 'block', fontFamily: 'Arial, sans-serif', fontWeight: 400, textAlign: 'center', whiteSpace: 'nowrap', paddingTop: `${8 * scale / dimensions.width * 100}cqw`, fontSize: `${captionSize * scale / dimensions.width * 100}cqw`, lineHeight: 1.374 }}>{settings.text}</span>}</> : settings.text}</div></div>}
    {settings?.layer === 'protect_background' && imageTextUrl && <img src={imageTextUrl} alt="" aria-hidden="true" onLoad={() => setMaskLoaded(imageTextUrl)} onError={() => setError('Background preview could not load. Please reload.')} style={{ display: 'none' }} />}
    {settings && ['protect_image', 'under_content', 'under_image'].includes(settings.layer) && imageTextUrl && <img
      src={imageTextUrl} alt="" aria-hidden="true" onLoad={() => setMaskLoaded(imageTextUrl)}
      onError={() => setError('Text protection preview could not load. Reload before applying.')}
      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', zIndex: 4, pointerEvents: 'none' }} />}
    {sourceType === 'pdf' && <canvas ref={textCanvas} aria-hidden="true" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', zIndex: 4, pointerEvents: 'none', visibility: settings?.layer === 'protect_text' && !loading && !error ? 'visible' : 'hidden' }} />}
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
