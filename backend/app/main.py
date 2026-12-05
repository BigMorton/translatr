import os

from dotenv import load_dotenv

load_dotenv()

# Debug check: verify on startup what engine is selected
print(f"--> ACTIVE OCR_ENGINE: {os.getenv('OCR_ENGINE')}")
print(
    f"--> GOOGLE CREDENTIALS PATH: {os.getenv('GOOGLE_APPLICATION_CREDENTIALS')}"
)

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.services.counter import calculate_sworn_pages
from app.services.extractor import (
    STAMP_BUFFER_PER_ANNOTATED_PAGE,
    process_document,
)
from app.services.pricing import (
    DeliveryTier,
    LanguagePair,
    PricingEstimate,
    TurnaroundUrgency,
    calculate_quote,
)

app = FastAPI(title="Translatr API", version="0.1.0")

# Allow Next.js frontend (localhost:3000) to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_FILESIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class TextPayload(BaseModel):
    text: str


class SwornPageBreakdown(BaseModel):
    raw_character_count: int
    sworn_page_count: int
    characters_per_sworn_page: int


class PageBreakdown(BaseModel):
    page_number: int
    used_ocr: bool
    source_type: str
    character_count: int
    image_count: int
    signature_count: int
    table_count: int
    stamp_buffer_chars: int
    confidence: float


class FileQuoteResponse(BaseModel):
    filename: str
    source_type: str
    used_ocr: bool
    physical_pages: int
    raw_character_count: int
    adjusted_character_count: int
    sworn_page_count: int
    word_count: int
    base_rate_per_page: float
    urgency_multiplier: float
    net_total: float
    vat_amount: float
    gross_total: float
    estimated_working_days: int
    is_empty: bool
    stamp_buffer_chars: int
    annotated_page_count: int
    per_page_stamp_buffers: list[int]
    pages: list[PageBreakdown]
    delivery_tier: DeliveryTier
    shipping_fee: float
    legal_warnings: list[str]


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/v1/count")
def count_characters(payload: TextPayload) -> SwornPageBreakdown:
    stats = calculate_sworn_pages(payload.text)
    return SwornPageBreakdown(**stats)


@app.post(
    "/api/v1/quote/file",
    response_model=FileQuoteResponse,
    status_code=status.HTTP_200_OK,
)
async def quote_document_file(
    file: UploadFile = File(...),
    language_pair: LanguagePair = Form(LanguagePair.EN_TO_PL),
    urgency: TurnaroundUrgency = Form(TurnaroundUrgency.STANDARD),
    has_stamps: bool = Form(False),
    delivery_tier: DeliveryTier = Form(DeliveryTier.QES_PDF),
) -> FileQuoteResponse:
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is missing from the uploaded file.",
        )

    file_bytes = await file.read()

    if len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(file_bytes) > MAX_FILESIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded file exceeds the maximum allowed size of {MAX_FILESIZE_BYTES} bytes.",
        )

    try:
        extraction = process_document(file_bytes=file_bytes, filename=file.filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    raw_char_count = len(extraction.text)
    word_count = len(extraction.text.split())

    # Per-page dynamic stamp buffer from detected annotations, with manual
    # override: if the user explicitly flags stamps, ensure at least one
    # standard buffer is applied.
    stamp_buffer = extraction.total_stamp_buffer_chars
    if has_stamps and stamp_buffer == 0:
        stamp_buffer = STAMP_BUFFER_PER_ANNOTATED_PAGE

    pricing: PricingEstimate = calculate_quote(
        raw_characters=raw_char_count,
        language_pair=language_pair,
        urgency=urgency,
        stamp_buffer_chars=stamp_buffer,
        delivery_tier=delivery_tier,
    )

    return FileQuoteResponse(
        filename=file.filename,
        source_type=extraction.source_type,
        used_ocr=extraction.used_ocr,
        physical_pages=extraction.physical_pages,
        raw_character_count=pricing.raw_characters,
        adjusted_character_count=pricing.adjusted_characters,
        sworn_page_count=pricing.statutory_pages,
        word_count=word_count,
        base_rate_per_page=pricing.base_rate_per_page,
        urgency_multiplier=pricing.urgency_multiplier,
        net_total=pricing.net_total,
        vat_amount=pricing.vat_amount,
        gross_total=pricing.gross_total,
        estimated_working_days=pricing.estimated_working_days,
        is_empty=len(extraction.text.strip()) == 0,
        stamp_buffer_chars=pricing.stamp_buffer_chars,
        annotated_page_count=extraction.annotated_page_count,
        per_page_stamp_buffers=extraction.per_page_stamp_buffers,
        pages=[
            PageBreakdown(
                page_number=p.page_number,
                used_ocr=p.used_ocr,
                source_type=p.source_type,
                character_count=len(p.text),
                image_count=p.image_count,
                signature_count=p.signature_count,
                table_count=p.table_count,
                stamp_buffer_chars=p.stamp_buffer_chars,
                confidence=p.confidence,
            )
            for p in extraction.pages
        ],
        delivery_tier=pricing.delivery_tier,
        shipping_fee=pricing.shipping_fee,
        legal_warnings=pricing.legal_warnings,
    )
