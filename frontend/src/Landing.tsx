import { ArrowDownToLine, ArrowRight, Check, FileText, Layers2, LockKeyhole, Plus, SlidersHorizontal, Sparkles, Stamp } from 'lucide-react';

export function SiteHeader({ editing }: { editing: boolean }) {
  return <header className="site-header">
    <a className="brand" href="#top" aria-label="ClearDoc home"><span className="brand-mark"><Layers2 size={23} /></span>ClearDoc<span className="brand-period">.</span></a>
    <nav aria-label="Main navigation"><a href="#how-it-works">How it works</a><a href="#why-cleardoc">Why ClearDoc</a><a href="#questions">FAQs</a></nav>
    <a className="header-cta" href={editing ? '#studio' : '#upload'}>{editing ? 'Your workspace' : 'Get started'}<ArrowRight size={16} /></a>
  </header>;
}

export function LandingHero({ busy, dragging, choose, sample, drag, drop }: {
  busy: boolean; dragging: boolean; choose: () => void; sample: () => void;
  drag: (value: boolean) => void; drop: (file?: File) => void;
}) {
  return <section className="landing-hero" id="upload">
    <div className="hero-kicker"><span /> THE LITTLE DETAILS MAKE IT YOURS</div>
    <h1>Your file.<br /><span>Your watermark.</span></h1>
    <p className="hero-description">Upload a PDF or any common image. Add a text or logo watermark and an optional note line.<br />Choose the position, style, and pages. Download a PDF.</p>
    <div className="hero-upload-frame">
      <button className={`hero-upload ${dragging ? 'is-dragging' : ''}`} disabled={busy} onClick={choose}
        onDragOver={event => { event.preventDefault(); if (!busy) drag(true); }} onDragLeave={() => drag(false)}
        onDrop={event => { event.preventDefault(); drag(false); drop(event.dataTransfer.files[0]); }}>
        <span className="hero-plus"><Plus size={36} strokeWidth={1.5} /></span>
        <strong>{busy ? 'Opening your document…' : 'Give me your file. Tell me what you want to do.'}</strong>
        <span>PDF or any common image · Up to 20 MB · Up to 50 pages</span>
      </button>
      <span className="upload-note">A fresh copy. Always.</span>
    </div>
    <button className="hero-sample" disabled={busy} onClick={sample}>No file handy? <span>Try a sample PDF</span><ArrowRight size={15} /></button>
    <div className="hero-benefits"><span><Check size={17} /> No account needed</span><span><SlidersHorizontal size={17} /> Make it your own</span><span><FileText size={17} /> Keep your original</span></div>
  </section>;
}

const benefits = [
  { icon: Stamp, title: 'A head start, not a blank page', text: 'Type your text in English or Vietnamese, or pick Draft, Confidential, Sample, or Copy. Use a logo instead, add a small note line, and save the whole setup as a template.', tone: 'purple' },
  { icon: SlidersHorizontal, title: 'Just the right amount of you', text: 'Pick a side or corner, or drag the watermark anywhere; it always stays inside the page. Choose its color, size, angle, and opacity, with labels that help you find a readable balance.', tone: 'peach' },
  { icon: FileText, title: 'Your original stays original', text: 'We create a separate processed PDF, so the document you uploaded stays untouched.', tone: 'green' },
  { icon: Layers2, title: 'See the difference', text: 'Review the layout as you edit, then compare the original and processed pages before downloading.', tone: 'peach' },
  { icon: LockKeyhole, title: 'A workspace for your session', text: 'Your documents are linked to your browser session. Files expire after 24 hours.', tone: 'green' },
  { icon: ArrowDownToLine, title: 'From your browser to a PDF', text: 'Upload, customize, and download in one place. No document editor to install.', tone: 'purple' },
];

export function LandingDetails() {
  return <>
    <section className="how-section content-section" id="how-it-works">
      <div className="section-intro"><span className="section-kicker">FROM UPLOAD TO ALL YOURS</span><h2>Make your mark.<br />In three simple steps.</h2></div>
      <div className="how-layout"><ol className="how-steps">
        <li><span>01</span><div><h3>Bring your document</h3><p>Drop in a PDF or an image (PNG, JPEG, WebP, AVIF, HEIC, GIF, BMP or TIFF), or explore with our sample PDF.</p></div></li>
        <li><span>02</span><div><h3>Find your finishing touch</h3><p>Write your text or choose a logo, pick a corner or side or drag it anywhere, set the style, add an optional note line, then choose all pages, the current page, or selected pages.</p></div></li>
        <li><span>03</span><div><h3>Check it. Download it. Done.</h3><p>Apply the watermark, compare the result, and download a PDF, even when you start with an image.</p></div></li>
      </ol><div className="document-art" aria-label="Illustration of a document with a Draft watermark" role="img"><div className="art-orbit" /><span className="art-float art-stamp"><Stamp size={29} /></span><div className="art-page art-page-back" /><div className="art-page"><span className="art-brand">YOUR NEXT BIG IDEA</span><div className="art-title">A work<br />in progress.</div><i /><i /><i /><i /><div className="art-watermark">DRAFT</div><span className="art-page-number">01 / YOUR DOCUMENT</span></div><span className="art-float art-check"><Check size={26} /></span><span className="art-caption">A little mark. A clear message.</span></div></div>
    </section>
    <section className="benefit-section content-section" id="why-cleardoc"><div className="section-intro centered"><span className="section-kicker">SMALL DETAILS, THOUGHTFULLY DONE</span><h2>A simpler way to leave a mark.</h2><p>Everything you need for a thoughtful finishing touch.</p></div><div className="benefit-grid">{benefits.map(({ icon: Icon, title, text, tone }) => <article className="benefit-card" key={title}><span className={`benefit-icon ${tone}`}><Icon size={25} strokeWidth={1.6} /></span><h3>{title}</h3><p>{text}</p></article>)}</div></section>
    <section className="faq-section content-section" id="questions"><div className="section-intro"><span className="section-kicker">GOOD TO KNOW</span><h2>A little clarity.</h2><p>A few answers before you get started.</p></div><div className="faq-list">
      <details><summary>Which files can I use?<Plus size={18} /></summary><p>Upload one PDF or image up to 20 MB: PNG, JPEG, WebP, AVIF, HEIC/HEIF (iPhone photos), GIF, BMP or TIFF. PDFs and multi-page TIFFs can have up to 50 pages; larger photos are scaled down to 16 megapixels. An image becomes a single-page PDF. Animated images, SVG, password-protected PDFs and Word documents are not supported.</p></details>
      <details><summary>Does the watermark go behind text and figures?<Plus size={18} /></summary><p>Yes. In PDFs the watermark stays whole beneath the original text, colored boxes and embedded images; opaque artwork can hide the part underneath. For images and scanned PDFs, text, tables, figures, colour panels, coloured stamps and dotted lines are detected and kept above the watermark. This works best on plain backgrounds; complex photos may not separate exactly, so preview every result. The note line is the exception: it is printed on top of everything, in italics.</p></details>
      <details><summary>Will the preview match my download?<Plus size={18} /></summary><p>The editing preview uses the same fonts, margins and positions as the export, but it is still an approximation. After processing, the result preview is generated from your actual PDF. Review it before sharing.</p></details>
      <details id="file-privacy"><summary>What happens to my files?<Plus size={18} /></summary><p>Files are stored on the server and access is tied to your browser session. They expire after 24 hours. Download links are valid for 15 minutes; using Download PDF requests a fresh link while the file is available. Reloading this tab restores your workspace while the file and browser session remain available. Closing the tab may clear the saved workspace.</p></details>
    </div></section>
  </>;
}

export function SiteFooter() {
  return <footer className="site-footer"><div className="footer-main"><div><a className="brand" href="#top"><span className="brand-mark"><Layers2 size={23} /></span>ClearDoc<span className="brand-period">.</span></a><p>A little clarity.<br />A document that feels like yours.</p></div><div className="footer-links"><strong>THE STUDIO</strong><a href="#top">Add a watermark</a><a href="#how-it-works">How it works</a><a href="#why-cleardoc">Why ClearDoc</a></div><div className="footer-links"><strong>THE DETAILS</strong><a href="#questions">FAQs & supported files</a><a href="#file-privacy">File storage & privacy</a><span>Images & PDFs in · Watermarked PDF out</span></div></div><div className="footer-bottom"><span>© {new Date().getFullYear()} ClearDoc. Made for the finishing touches.</span><span><Sparkles size={14} /> A little mark. A clear message.</span></div></footer>;
}
