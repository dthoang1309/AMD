"""Exercise image input, page selection, layering, and PDF output on the local stack."""
from pathlib import Path
from uuid import uuid4
import httpx
import pymupdf
from smoke_test import BASE_URL, wait


def main():
    artifacts = Path('artifacts')
    artifacts.mkdir(exist_ok=True)
    with pymupdf.open() as pdf:
        for number in range(3):
            page = pdf.new_page(width=420, height=595)
            page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
            page.insert_text((40, 70), f'ORIGINAL PAGE {number + 1}', fontsize=22)
            page.insert_text((40, 300), 'This content remains readable.', fontsize=15)
        source = pdf.tobytes()
        image = pdf[0].get_pixmap().tobytes('png')
        jpeg = pdf[0].get_pixmap().tobytes('jpeg')
    (artifacts / 'three-pages.pdf').write_bytes(source)
    (artifacts / 'image-input.png').write_bytes(image)
    with httpx.Client(base_url=BASE_URL, headers={'Origin': BASE_URL}, timeout=30) as client:
        client.get('/api/session').raise_for_status()

        def upload(data, filename):
            response = client.post('/api/documents', files={'file': (filename, data)})
            response.raise_for_status()
            return response.json()

        def process(document, settings):
            body = {'document_id': document['id'], 'request_id': str(uuid4()), 'operation': 'add', 'settings': settings}
            response = client.post('/api/jobs', json=body)
            response.raise_for_status()
            assert client.post('/api/jobs', json=body).json()['id'] == response.json()['id']
            job = wait(client, response.json()['id'])
            assert job['status'] == 'COMPLETED', job
            result = client.get(job['download_url'])
            result.raise_for_status()
            assert result.headers['content-type'].startswith('application/pdf')
            assert client.get(f"/api/jobs/{job['id']}/preview/result/0").content.startswith(b'\x89PNG')
            return result.content

        document = upload(source, 'three-pages.pdf')
        layered = process(document, {'text': 'LAYERED', 'layer': 'under_content', 'opacity': 1, 'font_size': 100})
        with pymupdf.open(stream=source) as original, pymupdf.open(stream=layered) as output:
            for before, after in zip(original, output):
                before_pixels = before.get_pixmap().samples
                after_pixels = after.get_pixmap().samples
                ink = [i for i in range(0, len(before_pixels), 3) if before_pixels[i:i+3] == bytes(3)]
                assert ink and all(after_pixels[i:i+3] == bytes(3) for i in ink)
                assert after.get_text().count('This content remains readable.') == 1
                assert before.get_pixmap().samples != after.get_pixmap().samples
        (artifacts / 'layered-text-result.pdf').write_bytes(layered)
        custom = process(document, {'text': 'MOVE', 'font_size': 20, 'rotation': 0, 'position': 'custom', 'position_x': 30, 'position_y': 65})
        with pymupdf.open(stream=custom) as output:
            for page in output:
                mark = page.search_for('MOVE')[0]
                assert abs((mark.x0 + mark.x1) / 2 - page.rect.width * .3) < .1
                assert abs((mark.y0 + mark.y1) / 2 - page.rect.height * .65) < .1
        (artifacts / 'custom-position-result.pdf').write_bytes(custom)
        selected = process(document, {'text': 'SELECTED', 'position': 'left', 'rotation': 0, 'page_scope': 'selected', 'pages': [1, 3], 'schema_version': 2})
        with pymupdf.open(stream=source) as original, pymupdf.open(stream=selected) as output:
            assert ['SELECTED' in page.get_text() for page in output] == [True, False, True]
            assert output[1].get_pixmap().samples == original[1].get_pixmap().samples
            assert all('ORIGINAL PAGE' in page.get_text() for page in output)
        current = process(document, {'text': 'ONE PAGE', 'page_scope': 'current', 'pages': [2], 'position': 'right'})
        with pymupdf.open(stream=current) as output:
            assert ['ONE PAGE' in page.get_text() for page in output] == [False, True, False]
        invalid = client.post('/api/jobs', json={'document_id': document['id'], 'request_id': str(uuid4()), 'operation': 'add', 'settings': {'page_scope': 'current', 'pages': [4]}})
        assert invalid.status_code == 422
        for operation, settings in [('remove', {'candidate_ids': ['a' * 64]}), ('add', {'text': 'OLD', 'layer': 'behind'})]:
            removed = client.post('/api/jobs', json={'document_id': document['id'], 'request_id': str(uuid4()), 'operation': operation, 'settings': settings})
            assert removed.status_code == 422, removed.text
        for data, filename, kind in [(image, 'image.png', 'png'), (jpeg, 'image.jpg', 'jpeg')]:
            image_doc = upload(data, filename)
            assert image_doc['page_count'] == 1 and image_doc['source_type'] == kind
            assert client.get(f"/api/documents/{image_doc['id']}/original").headers['content-type'] == f'image/{kind}'
            output = process(image_doc, {'text': 'IMAGE WATERMARK', 'layer': 'under_image', 'opacity': .4, 'position': 'bottom'})
            with pymupdf.open(stream=output) as pdf:
                assert len(pdf) == 1 and 'IMAGE WATERMARK' in pdf[0].get_text()
            (artifacts / f'{kind}-watermarked.pdf').write_bytes(output)
        assert client.post('/api/documents', files={'file': ('fake.png', b'not an image')}).status_code == 422
        # The content decides the stored format, not the extension: a PNG named .jpg is stored as PNG.
        renamed = client.post('/api/documents', files={'file': ('mismatch.jpg', image)})
        assert renamed.status_code == 201 and renamed.json()['source_type'] == 'png', renamed.text
        (artifacts / 'selected-pages-result.pdf').write_bytes(selected)
    print('PASS: PNG/JPEG -> PDF, selected/current pages, content layering, original preservation, validation, idempotency, previews, and downloads.')


if __name__ == '__main__':
    main()
