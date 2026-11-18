"""Isolated, time-bounded document processing child process."""

import json
import sys

from common.image_layers import foreground_image, watermark_image_layers
from common.pdf_layers import prepare_pdf_layers, watermark_pdf_layers
from common.background import prepare_background, watermark_background
from common.image_text import prepare_image_text, watermark_image
from common import storage
from common.contracts import WatermarkSettings, RemovalSettings
from common.pdf import UnsupportedDocument, add_watermark, preview_pages, analyze_watermarks, remove_watermarks, source_to_pdf


def run(payload):
    data = payload["data"]
    prefix = f"documents/{data['document_id']}/jobs/{payload['job_id']}"
    if payload["type"] == "ProcessingRequested":
        source = storage.get(data["source_key"])
        operation = data.get("operation", "add")
        if operation == "prepare_image_layers":
            key = f"{prefix}/foreground.png"
            storage.put(key, foreground_image(source), "image/png")
            return {"text_mask_key": key}
        if operation == "prepare_layers":
            key = f"{prefix}/foreground.png"
            storage.put(key, prepare_pdf_layers(source, data["settings"]["page"]), "image/png")
            return {"text_mask_key": key}
        if operation == "prepare_background":
            key = f"{prefix}/background-mask.png"
            storage.put(key, prepare_background(source, data["settings"]["page"]), "image/png")
            return {"text_mask_key": key}
        if operation == "prepare_image":
            key = f"{prefix}/text-mask.png"
            storage.put(key, prepare_image_text(source), "image/png")
            return {"text_mask_key": key}
        if operation == "analyze":
            return {"candidates": analyze_watermarks(source)}
        if operation == "remove":
            settings = RemovalSettings.model_validate(data["settings"])
            result = remove_watermarks(source, settings.candidate_ids)
        elif operation == "add":
            settings = WatermarkSettings.model_validate(data["settings"])
            if settings.kind != 'text':
                if not data.get('asset_key'):
                    raise UnsupportedDocument('Template image is unavailable. Upload it again.')
                settings._asset_bytes = storage.get(data['asset_key'])
            result = watermark_image_layers(source, settings) if settings.layer == 'under_image' else watermark_pdf_layers(source, settings) if settings.layer == 'under_content' else watermark_background(source, settings) if settings.layer == 'protect_background' else watermark_image(source, settings) if settings.layer == 'protect_image' else add_watermark(source_to_pdf(source), settings)
        else:
            raise UnsupportedDocument("Unsupported operation.")
        key = f"{prefix}/result.pdf"
        storage.put(key, result, "application/pdf")
        return {"result_key": key}
    result = {"original": [], "result": []}
    for variant, source in (("original", data["source_key"]), ("result", data["result_key"])):
        for index, png in preview_pages(storage.get(source)):
            key = f"{prefix}/preview/{variant}/{index}.png"
            storage.put(key, png, "image/png")
            result[variant].append(key)
    return {"previews": result}


if __name__ == "__main__":
    try:
        print(json.dumps(run(json.load(sys.stdin))))
    except UnsupportedDocument as error:
        print(json.dumps({"permanent_error": str(error)}))
        sys.exit(2)

