from uuid import uuid4

import pymupdf
import pytest
from pydantic import ValidationError

from common.contracts import JobRequest, WatermarkSettings
from common.pdf import UnsupportedDocument, add_watermark, analyze_watermarks, remove_watermarks
from test_pdf import sample_pdf


def test_removal_restores_original_pixels_and_preserves_rotated_pages():
    source = sample_pdf()
    marked = add_watermark(source, WatermarkSettings())
    candidates = analyze_watermarks(marked)
    assert candidates and all(item['text'] == 'DRAFT' for item in candidates)
    cleaned = remove_watermarks(marked, [item['id'] for item in candidates])
    with pymupdf.open(stream=source) as original, pymupdf.open(stream=cleaned) as result:
        assert len(result) == len(original)
        for before, after in zip(original, result):
            assert before.rect == after.rect
            assert before.get_pixmap().samples == after.get_pixmap().samples
            assert 'DRAFT' not in after.get_text()
            assert 'Original content must remain readable.' in after.get_text()
    assert analyze_watermarks(cleaned) == []


def test_selective_removal_keeps_other_watermark_and_overlapping_content():
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((100, 420), 'Original content beneath the watermark', fontsize=20)
        source = document.tobytes()
    draft = add_watermark(source, WatermarkSettings(text='DRAFT'))
    marked = add_watermark(draft, WatermarkSettings(text='SAMPLE', rotation=0))
    selected = [item['id'] for item in analyze_watermarks(marked) if item['text'] == 'SAMPLE']
    cleaned = remove_watermarks(marked, selected)
    with pymupdf.open(stream=draft) as expected, pymupdf.open(stream=cleaned) as result:
        assert expected[0].get_pixmap().samples == result[0].get_pixmap().samples
        assert 'Original content beneath the watermark' in result[0].get_text()
        assert 'DRAFT' in result[0].get_text()
        assert 'SAMPLE' not in result[0].get_text()


def test_merged_content_and_plain_text_are_not_candidates():
    source = sample_pdf()
    assert analyze_watermarks(source) == []
    marked = add_watermark(source, WatermarkSettings())
    with pymupdf.open(stream=marked) as document:
        for page in document:
            page.clean_contents()
        merged = document.tobytes()
    assert analyze_watermarks(merged) == []
    with pytest.raises(UnsupportedDocument):
        remove_watermarks(source, ['0' * 64])


@pytest.mark.parametrize('operation,settings', [('analyze', {}), ('remove', {'candidate_ids': ['a' * 64]}), ('add', {'text': 'DRAFT'})])
def test_operation_contract(operation, settings):
    request = JobRequest(document_id=uuid4(), request_id=uuid4(), operation=operation, settings=settings)
    assert request.operation == operation


@pytest.mark.parametrize('operation,settings', [('remove', {}), ('remove', {'candidate_ids': []}), ('remove', {'candidate_ids': ['invalid']}), ('analyze', {'text': 'DRAFT'}), ('add', {'candidate_ids': ['a' * 64]})])
def test_rejects_mismatched_settings(operation, settings):
    with pytest.raises(ValidationError):
        JobRequest(document_id=uuid4(), request_id=uuid4(), operation=operation, settings=settings)
