import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Maximize } from 'lucide-react';

export default function ZoomPreview({ children, comparison, zoom, onZoom }: {
  children: ReactNode; comparison: boolean; zoom: number; onZoom: (value: number) => void;
}) {
  const viewport = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const columns = comparison ? 2 : 1;
  const pageWidth = Math.max(80, Math.min(700, (width - 48 - (columns - 1) * 18) / columns)) * zoom / 100;
  function fit() {
    onZoom(100);
    viewport.current?.scrollTo({ top: 0, left: 0 });
  }
  return <>
    <div className="zoom-toolbar" role="group" aria-label="Document zoom">
      <label htmlFor="document-zoom">Zoom</label>
      <input id="document-zoom" className="zoom-slider" type="range" min={50} max={300} step={1}
        value={zoom} aria-valuetext={`${zoom} percent`} onChange={event => onZoom(Number(event.target.value))}
        style={{ '--zoom-progress': `${(zoom - 50) / 250 * 100}%` } as React.CSSProperties} />
      <output htmlFor="document-zoom" aria-label="Zoom level">{zoom}%</output>
      <button type="button" className="zoom-fit" onClick={fit}><Maximize size={14} /> Fit</button>
      <span className="zoom-help">Scroll to explore when zoomed in.</span>
    </div>
    <div ref={viewport} className="preview-stage zoom-viewport" tabIndex={0} role="region" aria-label="Scrollable document preview">
      <div className="zoom-content" style={{ width: pageWidth * columns + (columns - 1) * 18, '--preview-page-width': `${pageWidth}px` } as React.CSSProperties}>
        {children}
      </div>
    </div>
  </>;
}
