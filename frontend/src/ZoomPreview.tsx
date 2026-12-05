import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Maximize } from 'lucide-react';

export default function ZoomPreview({ children, comparison, zoom, onZoom, aspect }: {
  children: ReactNode; comparison: boolean; zoom: number; onZoom: (value: number) => void;
  aspect?: number;   // Page height / width, so 100% shows the whole page.
}) {
  const viewport = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 600, height: 0 });
  useEffect(() => {
    const element = viewport.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  // Only the docked desktop preview has a fixed height to fit; on phones the page scrolls with the screen.
  const docked = typeof window !== 'undefined' && !!window.matchMedia?.('(min-width: 761px)').matches;
  const pageWidth = fittedPageWidth(docked ? size : { ...size, height: 0 }, comparison ? 2 : 1, aspect) * zoom / 100;
  const columns = comparison ? 2 : 1;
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

/**
 * Page width at 100% zoom: as wide as the viewport allows and, when the
 * viewport has a height (the docked desktop preview), short enough for the
 * whole page to be visible without scrolling.
 */
export function fittedPageWidth(viewport: { width: number; height: number }, columns: number, aspect?: number): number {
  const byWidth = (viewport.width - (columns - 1) * 18) / columns;
  // Leave room for the small page label above processed previews.
  const byHeight = aspect && viewport.height > 0 ? (viewport.height - 24) / aspect : Infinity;
  return Math.max(80, Math.min(700, byWidth, byHeight));
}
