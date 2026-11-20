"""Isolated, time-bounded document processing child process."""

import json
import sys

from pydantic import ValidationError

from common import storage
from common.contracts import WatermarkSettings
from common.image_layers import analyze_image, watermark_image_layers
from common.pdf import UnsupportedDocument, preview_pages
from common.pdf_layers import prepare_pdf_layers, watermark_pdf_layers


def prepare(operation, source, settings):
    """Render a private transparent foreground and its detected layout."""
    if operation == "prepare_image_layers":
        return analyze_image(source)
    if operation == "prepare_layers":
        return prepare_pdf_layers(source, settings["page"])
    raise UnsupportedDocument("Unsupported operation.")


def watermark(source, data):
    settings = WatermarkSettings.model_validate(data["settings"])
    if settings.kind != "text":
        if not data.get("asset_key"):
            raise UnsupportedDocument("Template image is unavailable. Upload it again.")
        settings._asset_bytes = storage.get(data["asset_key"])
    if settings.layer == "under_image":
        return watermark_image_layers(source, settings)
    return watermark_pdf_layers(source, settings)


def run(payload):
    data = payload["data"]
    prefix = f"documents/{data['document_id']}/jobs/{payload['job_id']}"
    if payload["type"] == "ProcessingRequested":
        source = storage.get(data["source_key"])
        operation = data.get("operation", "add")
        if operation != "add":
            key = f"{prefix}/foreground.png"
            foreground, layout = prepare(operation, source, data["settings"])
            storage.put(key, foreground, "image/png")
            return {"text_mask_key": key, "layout": layout}
        key = f"{prefix}/result.pdf"
        storage.put(key, watermark(source, data), "application/pdf")
        return {"result_key": key}
    result = {"original": [], "result": []}
    for variant, source in (("original", data["source_key"]), ("result", data["result_key"])):
        for index, png in preview_pages(storage.get(source)):
            key = f"{prefix}/preview/{variant}/{index}.png"
            storage.put(key, png, "image/png")
            result[variant].append(key)
    return {"previews": result}


if __name__ == "__main__":
    # Stdout carries only the JSON result; send any library chatter to stderr.
    output, sys.stdout = sys.stdout, sys.stderr
    try:
        print(json.dumps(run(json.load(sys.stdin))), file=output)
    except UnsupportedDocument as error:
        print(json.dumps({"permanent_error": str(error)}), file=output)
        sys.exit(2)
    except ValidationError:
        # Retrying cannot fix settings that this release no longer accepts.
        print(json.dumps({"permanent_error": "These watermark settings are no longer supported. Apply the watermark again."}), file=output)
        sys.exit(2)
