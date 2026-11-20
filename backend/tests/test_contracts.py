from uuid import uuid4

import pytest
from pydantic import ValidationError

from common.contracts import ImagePreparationSettings, JobRequest, PagePreparationSettings, WatermarkSettings


def request(operation, settings):
    return JobRequest(document_id=uuid4(), request_id=uuid4(), operation=operation, settings=settings)


@pytest.mark.parametrize('operation,settings,expected', [
    ('add', {'text': 'DRAFT'}, WatermarkSettings),
    ('prepare_layers', {'page': 2}, PagePreparationSettings),
    ('prepare_image_layers', {}, ImagePreparationSettings),
])
def test_operation_selects_its_settings(operation, settings, expected):
    assert isinstance(request(operation, settings).settings, expected)


@pytest.mark.parametrize('operation,settings', [
    ('analyze', {}), ('remove', {'candidate_ids': ['a' * 64]}),
    ('prepare_image', {}), ('prepare_background', {'page': 1}),
    ('prepare_layers', {'text': 'DRAFT'}), ('prepare_image_layers', {'page': 1}),
])
def test_removed_operations_and_mismatched_settings_are_rejected(operation, settings):
    with pytest.raises(ValidationError):
        request(operation, settings)


@pytest.mark.parametrize('layer', ['front', 'behind', 'protect_text', 'protect_image', 'protect_background'])
def test_removed_layer_modes_are_rejected(layer):
    with pytest.raises(ValidationError):
        WatermarkSettings(layer=layer)


def test_default_layer_is_native_pdf_layering():
    assert WatermarkSettings().layer == 'under_content'
