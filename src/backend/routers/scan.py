# ==============================================================
# ROUTER: SCAN — POST /api/scan/edition, the disc-photo OCR endpoint
# ==============================================================

"""The disc-packaging photo scan endpoint - POST /api/scan/edition.

Accepts up to two photos (front/back of a disc case), OCRs each with
services/edition_scan.py, and returns whatever fields it could confidently
read. All the actual OCR/parsing logic lives in that service module; this
file is just the HTTP plumbing (upload validation, size limits, error
responses) around it.
"""

import pytesseract
from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.schemas import EditionScanOut
from backend.services.edition_scan import parse_packaging_text, run_ocr

router = APIRouter(prefix="/scan", tags=["scan"])

_MAX_UPLOAD_BYTES = 15 * 1024 * 1024


def _read_image(file: UploadFile | None) -> bytes | None:
    if file is None:
        return None
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail=f"{file.filename or 'File'} is not an image")

    data = file.file.read()
    if len(data) > _MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail=f"{file.filename or 'File'} is too large (max 15MB)")
    return data


# A plain `def` route (not `async def`, unlike every other router) so FastAPI
# runs it in Starlette's threadpool - correct for pytesseract's blocking,
# CPU-bound Tesseract subprocess call, which would otherwise stall the event
# loop for every other request while OCR runs.
@router.post("/edition", response_model=EditionScanOut)
def scan_edition_photos(
    front: UploadFile | None = File(None),
    back: UploadFile | None = File(None),
) -> EditionScanOut:
    if front is None and back is None:
        raise HTTPException(status_code=400, detail="Provide at least one photo (front and/or back)")

    front_bytes = _read_image(front)
    back_bytes = _read_image(back)

    try:
        texts = [run_ocr(data) for data in (front_bytes, back_bytes) if data is not None]
    except pytesseract.TesseractNotFoundError as error:
        raise HTTPException(
            status_code=502,
            detail="Tesseract OCR is not installed or not found - set TESSERACT_CMD in .env",
        ) from error

    return parse_packaging_text("\n".join(texts))
