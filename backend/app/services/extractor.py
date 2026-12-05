import io
import os
from dataclasses import dataclass
from typing import Any, Protocol

from pypdf import PdfReader, PdfWriter

# Character allowance added per page that contains detected stamps / seals /
# signatures (statutory annotation buffer under Ustawa o zawodzie tłumacza).
STAMP_BUFFER_PER_ANNOTATED_PAGE = 250


@dataclass
class PageResult:
    """Result of processing a single page of a document."""

    page_number: int
    text: str
    used_ocr: bool
    source_type: str  # "digital_pdf" | "scanned_pdf" | "hybrid_pdf" | "image" | "text"
    image_count: int = 0
    signature_count: int = 0
    table_count: int = 0
    confidence: float = 1.0

    @property
    def has_annotations(self) -> bool:
        """True when the page contains detected stamps, seals, or signatures."""
        return self.image_count > 0 or self.signature_count > 0

    @property
    def stamp_buffer_chars(self) -> int:
        """Character buffer for statutory annotations on this page."""
        return STAMP_BUFFER_PER_ANNOTATED_PAGE if self.has_annotations else 0


@dataclass
class ExtractionResult:
    """Result of processing a full document, with a per-page breakdown."""

    pages: list[PageResult]
    physical_pages: int
    used_ocr: bool
    source_type: str

    @property
    def text(self) -> str:
        """Aggregated text from all pages (backward-compatible flat string)."""
        return "\n\n".join(p.text for p in self.pages if p.text.strip()).strip()

    @property
    def per_page_stamp_buffers(self) -> list[int]:
        """Per-page stamp character buffers (one entry per page)."""
        return [p.stamp_buffer_chars for p in self.pages]

    @property
    def total_stamp_buffer_chars(self) -> int:
        """Sum of all per-page stamp buffers."""
        return sum(self.per_page_stamp_buffers)

    @property
    def annotated_page_count(self) -> int:
        """Number of pages with detected stamps / seals / signatures."""
        return sum(1 for p in self.pages if p.has_annotations)


class OcrEngine(Protocol):
    def extract_page(
        self, page_bytes: bytes, mime_type: str, page_number: int = 1
    ) -> PageResult:
        """Extract a single page using an OCR service.

        Returns a PageResult with extracted text, detected block counts
        (images, signatures, tables), and a confidence score in [0.0, 1.0].
        """
        ...


class MockOcrEngine:
    """Mock OCR engine for offline testing — zero API calls."""

    def __init__(
        self,
        stub_text: str = "Mock extracted text",
        stub_images: int = 0,
        stub_signatures: int = 0,
        stub_tables: int = 0,
        stub_confidence: float = 0.95,
    ) -> None:
        self.stub_text = stub_text
        self.stub_images = stub_images
        self.stub_signatures = stub_signatures
        self.stub_tables = stub_tables
        self.stub_confidence = stub_confidence

    def extract_page(
        self, page_bytes: bytes, mime_type: str, page_number: int = 1
    ) -> PageResult:
        source = "scanned_pdf" if mime_type == "application/pdf" else "image"
        return PageResult(
            page_number=page_number,
            text=self.stub_text,
            used_ocr=True,
            source_type=source,
            image_count=self.stub_images,
            signature_count=self.stub_signatures,
            table_count=self.stub_tables,
            confidence=self.stub_confidence,
        )


class GoogleVisionEngine:
    """Legacy Google Cloud Vision engine — kept for reference.

    Not used in the per-page routing path; MistralOcrEngine is the
    intended production engine.
    """

    def __init__(self, client: Any | None = None) -> None:
        if client:
            self.client = client
        else:
            from google.cloud import vision

            self.client = vision.ImageAnnotatorClient()

    def extract_page(
        self, page_bytes: bytes, mime_type: str, page_number: int = 1
    ) -> PageResult:
        from google.cloud import vision

        image = vision.Image(content=page_bytes)
        response = self.client.document_text_detection(image=image)
        if response.error.message:
            raise RuntimeError(f"Google Vision API error: {response.error.message}")
        fta = response.full_text_annotation
        text = (fta.text if fta else "").strip()
        source = "scanned_pdf" if mime_type == "application/pdf" else "image"
        return PageResult(
            page_number=page_number,
            text=text,
            used_ocr=True,
            source_type=source,
            confidence=0.9 if text else 0.0,
        )


def get_ocr_engine() -> OcrEngine:
    """Factory function to get the appropriate OCR engine based on environment."""
    engine_type = os.getenv("OCR_ENGINE", "mock").lower()
    if engine_type == "google":
        return GoogleVisionEngine()
    return MockOcrEngine()


def _page_to_pdf_bytes(reader: PdfReader, page_index: int) -> bytes:
    """Extract a single page from a PdfReader as standalone PDF bytes."""
    writer = PdfWriter()
    writer.add_page(reader.pages[page_index])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _route_pdf_page(
    page: Any,
    page_number: int,
    page_index: int,
    reader: PdfReader,
    ocr_engine: OcrEngine,
    text_threshold: int = 50,
) -> PageResult:
    """Evaluate a single PDF page and route to local extraction or OCR.

    Local pypdf extraction is used only when BOTH conditions hold:
      - len(page_text) >= text_threshold  (default 50)
      - len(page.images) == 0

    Otherwise the page is sent to the OCR engine as a single-page PDF.
    """
    page_text = (page.extract_text() or "").strip()
    image_count = len(page.images)

    if len(page_text) >= text_threshold and image_count == 0:
        return PageResult(
            page_number=page_number,
            text=page_text,
            used_ocr=False,
            source_type="digital_pdf",
            image_count=0,
            signature_count=0,
            table_count=0,
            confidence=1.0,
        )

    # Route to OCR — send the single page as PDF bytes
    page_bytes = _page_to_pdf_bytes(reader, page_index)
    result = ocr_engine.extract_page(
        page_bytes, "application/pdf", page_number=page_number
    )
    # Preserve the page's own image count if OCR did not report any
    if result.image_count == 0 and image_count > 0:
        result.image_count = image_count
    return result


def process_document(
    file_bytes: bytes,
    filename: str,
    ocr_engine: OcrEngine | None = None,
    text_threshold: int = 50,
) -> ExtractionResult:
    """Process an uploaded document with per-page hybrid routing.

    PDFs are evaluated page by page: clean digital pages (>= threshold chars,
    zero images) use local pypdf; everything else is routed to the OcrEngine.
    """
    lower_name = filename.lower()
    ocr = ocr_engine if ocr_engine is not None else get_ocr_engine()

    # Plain text files (.txt)
    if lower_name.endswith(".txt"):
        text = file_bytes.decode("utf-8", errors="ignore")
        return ExtractionResult(
            pages=[
                PageResult(
                    page_number=1,
                    text=text,
                    used_ocr=False,
                    source_type="text",
                    confidence=1.0,
                )
            ],
            physical_pages=1,
            used_ocr=False,
            source_type="text",
        )

    # Image files (.jpg, .jpeg, .png, .tiff, .bmp)
    if lower_name.endswith((".jpg", ".jpeg", ".png", ".tiff", ".bmp")):
        mime = "image/png" if lower_name.endswith(".png") else "image/jpeg"
        page_result = ocr.extract_page(file_bytes, mime, page_number=1)
        return ExtractionResult(
            pages=[page_result],
            physical_pages=1,
            used_ocr=True,
            source_type="image",
        )

    # PDF files (.pdf) — per-page hybrid routing
    if lower_name.endswith(".pdf"):
        stream = io.BytesIO(file_bytes)
        reader = PdfReader(stream)
        page_results: list[PageResult] = []
        any_ocr = False

        for idx, page in enumerate(reader.pages):
            result = _route_pdf_page(
                page=page,
                page_number=idx + 1,
                page_index=idx,
                reader=reader,
                ocr_engine=ocr,
                text_threshold=text_threshold,
            )
            if result.used_ocr:
                any_ocr = True
            page_results.append(result)

        # Determine overall source_type
        if any_ocr:
            all_ocr = all(p.used_ocr for p in page_results)
            source_type = "scanned_pdf" if all_ocr else "hybrid_pdf"
        else:
            source_type = "digital_pdf"

        return ExtractionResult(
            pages=page_results,
            physical_pages=len(reader.pages),
            used_ocr=any_ocr,
            source_type=source_type,
        )

    raise ValueError(
        f"Unsupported file format: {filename}. "
        "Supported formats are: .txt, .pdf, .jpg, .jpeg, .png, .tiff, .bmp"
    )
