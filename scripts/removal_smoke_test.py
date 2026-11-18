"""Verify real queued analysis and selective removal against the local stack."""
from pathlib import Path
from uuid import uuid4

import httpx
import pymupdf

from smoke_test import BASE_URL, wait


def main():
    with httpx.Client(base_url=BASE_URL, headers={"Origin": BASE_URL}, timeout=30) as client:
        client.get('/api/session').raise_for_status()
        source = client.get('/api/sample').content

        def upload(data):
            response = client.post('/api/documents', files={'file': ('removal-sample.pdf', data, 'application/pdf')})
            response.raise_for_status()
            return response.json()['id']

        def submit(document, operation, settings, expected='COMPLETED'):
            body = {'document_id': document, 'request_id': str(uuid4()), 'operation': operation, 'settings': settings}
            response = client.post('/api/jobs', json=body)
            response.raise_for_status()
            identifier = response.json()['id']
            assert client.post('/api/jobs', json=body).json()['id'] == identifier
            job = wait(client, identifier)
            assert job['status'] == expected, job
            return job

        clean_id = upload(source)
        empty = submit(clean_id, 'analyze', {})
        assert empty['candidates'] == [] and empty['download_url'] is None
        added = submit(clean_id, 'add', {'text': 'REMOVAL DEMO'})
        marked = client.get(added['download_url']).content
        marked_id = upload(marked)
        analysis = submit(marked_id, 'analyze', {})
        assert analysis['candidates'] and analysis['candidates'][0]['text'] == 'REMOVAL DEMO'
        ids = [item['id'] for item in analysis['candidates']]
        removed = submit(marked_id, 'remove', {'candidate_ids': ids})
        response = client.get(removed['download_url'])
        response.raise_for_status()
        assert 'cleaned.pdf' in response.headers['content-disposition']
        with pymupdf.open(stream=source) as original, pymupdf.open(stream=response.content) as cleaned:
            assert original[0].get_pixmap().samples == cleaned[0].get_pixmap().samples
            assert 'REMOVAL DEMO' not in cleaned[0].get_text()
        assert client.get(f"/api/jobs/{removed['id']}/preview/result/0").content.startswith(b'\x89PNG')
        rejected = submit(marked_id, 'remove', {'candidate_ids': ['0' * 64]}, expected='FAILED')
        assert rejected['download_url'] is None
        with httpx.Client(base_url=BASE_URL) as other:
            other.get('/api/session').raise_for_status()
            assert other.get(f"/api/jobs/{analysis['id']}").status_code == 404
            assert other.get(removed['download_url']).status_code == 403
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/removal-input.pdf').write_bytes(marked)
        Path('artifacts/removal-result.pdf').write_bytes(response.content)
        print('PASS: queued analysis, no candidates, selective removal, pixel preservation, previews, download, idempotency, invalid selection, and isolation.')


if __name__ == '__main__':
    main()
