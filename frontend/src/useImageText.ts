import { useEffect, useRef, useState } from 'react';
import { api, type DocumentInfo, type Layout } from './api';

type Preparation = { documentId: string; url?: string; layout?: Layout | null; error?: string };
type PreparationJob = { id: string; status: string; error?: string; text_mask_ready?: boolean; layout?: Layout | null };

export default function useImageText(document: DocumentInfo | null, connected: boolean, page: number) {
  const [state, setState] = useState<Preparation | null>(null);
  const [attempt, setAttempt] = useState(0);
  const request = useRef<{ key: string; id: string } | undefined>(undefined);
  const image = !!document;
  useEffect(() => {
    if (!connected || !image || !document) return;
    const documentId = document.id;
    const key = `${documentId}:${page}:${attempt}`;
    if (request.current?.key !== key) request.current = { key, id: crypto.randomUUID() };
    const requestId = request.current.id;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setState({ documentId: `${documentId}:${page}` });
    const started = Date.now();
    function fail(error: unknown) {
      if (!cancelled) setState({ documentId: `${documentId}:${page}`, error: (error as Error).message });
    }
    async function poll(id: string) {
      try {
        const job = await api<PreparationJob>(`/api/jobs/${id}`);
        if (cancelled) return;
        if (job.status === 'FAILED') throw new Error(job.error || 'Layer preparation failed.');
        if (job.text_mask_ready) {
          setState({ documentId: `${documentId}:${page}`, url: `/api/jobs/${id}/text-mask`, layout: job.layout });
          return;
        }
        if (Date.now() - started > 120_000) throw new Error('Layer preparation is taking too long. Please retry.');
        timer = setTimeout(() => void poll(id), 1200);
      } catch (error) { fail(error); }
    }
    void api<PreparationJob>('/api/jobs', { method: 'POST', body: JSON.stringify({
      document_id: documentId, request_id: requestId, operation: document.source_type === 'png' || document.source_type === 'jpeg' ? 'prepare_image_layers' : 'prepare_layers', settings: document.source_type === 'png' || document.source_type === 'jpeg' ? {} : { page: page + 1 },
    }), headers: { 'Content-Type': 'application/json' } }).then(job => {
      if (!cancelled) void poll(job.id);
    }).catch(fail);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [document?.id, image, connected, attempt, page]);
  const current = state?.documentId === `${document?.id}:${page}` ? state : null;
  return { url: current?.url, layout: current?.layout ?? null, error: current?.error, pending: image && !current?.url && !current?.error,
    retry: () => setAttempt(value => value + 1), required: image };
}
