import io

from pypdf import PageObject, PdfWriter

from app.services.extractor import (
    MockOcrEngine,
    PageResult,
    process_document,
)

# ---------------------------------------------------------------------------
# Test helpers: minimal raw-PDF builders for deterministic fixtures
# ---------------------------------------------------------------------------


def _build_pdf(page_specs: list[dict]) -> bytes:
    """Build a minimal multi-page PDF from page specs.

    Each spec is a dict with:
      - text: str  — text to render on the page (empty = blank / scanned)
      - has_image: bool — embed a 1x1 image XObject (simulates a stamp)
    """
    parts: list[bytes] = [b"%PDF-1.4\n"]
    offsets: dict[int, int] = {}

    def add_obj(num: int, body: str) -> None:
        offsets[num] = sum(len(p) for p in parts)
        parts.append(f"{num} 0 obj\n{body}\nendobj\n".encode("latin-1"))

    def add_obj_raw(num: int, header: str, data: bytes) -> None:
        offsets[num] = sum(len(p) for p in parts)
        parts.append(
            f"{num} 0 obj\n{header}\nstream\n".encode("latin-1")
            + data
            + b"\nendstream\nendobj\n"
        )

    n = len(page_specs)
    font_num = 3
    page_start = 4
    image_objs: dict[int, int] = {}
    next_obj = page_start + n * 2
    for i, spec in enumerate(page_specs):
        if spec.get("has_image"):
            image_objs[i] = next_obj
            next_obj += 1

    add_obj(1, "<</Type/Catalog/Pages 2 0 R>>")
    kids = " ".join(f"{page_start + i * 2} 0 R" for i in range(n))
    add_obj(2, f"<</Type/Pages/Kids[{kids}]/Count {n}>>")
    add_obj(font_num, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")

    for i, spec in enumerate(page_specs):
        page_num = page_start + i * 2
        content_num = page_num + 1
        text = spec.get("text", "")
        has_image = spec.get("has_image", False)

        font_res = f"/Font <</F1 {font_num} 0 R>>"
        if has_image:
            xobj_res = f"/XObject <</Im1 {image_objs[i]} 0 R>>"
            resources = f"<<{font_res} {xobj_res}>>"
        else:
            resources = f"<<{font_res}>>"

        add_obj(
            page_num,
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]"
            f"/Contents {content_num} 0 R/Resources {resources}>>",
        )

        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content = f"BT /F1 12 Tf 100 700 Td ({safe}) Tj ET"
        if has_image:
            content += " q 50 0 0 50 200 200 cm /Im1 Do Q"
        cb = content.encode("latin-1")
        add_obj(
            content_num,
            f"<</Length {len(cb)}>>\nstream\n{content}\nendstream",
        )

    pixel = b"\xff\x00\x00"
    for obj_num in image_objs.values():
        add_obj_raw(
            obj_num,
            "<</Type/XObject/Subtype/Image/Width 1/Height 1"
            "/ColorSpace/DeviceRGB/BitsPerComponent 8/Length 3>>",
            pixel,
        )

    max_obj = next_obj - 1
    xref_pos = sum(len(p) for p in parts)
    xref = f"xref\n0 {max_obj + 1}\n0000000000 65535 f \n"
    for i in range(1, max_obj + 1):
        if i in offsets:
            xref += f"{offsets[i]:010d} 00000 n \n"
        else:
            xref += "0000000000 65535 f \n"
    parts.append(xref.encode("latin-1"))
    parts.append(
        f"trailer\n<</Size {max_obj + 1}/Root 1 0 R>>"
        f"\nstartxref\n{xref_pos}\n%%EOF".encode("latin-1")
    )
    return b"".join(parts)


def create_blank_pdf() -> bytes:
    writer = PdfWriter()
    page = PageObject.create_blank_page(width=612, height=792)
    writer.add_page(page)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Existing tests (backward compatibility)
# ---------------------------------------------------------------------------


def test_plain_text_processing():
    sample = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    res = process_document(sample, "document.txt")

    assert res.source_type == "text"
    assert not res.used_ocr
    assert res.physical_pages == 1
    assert "consectetur" in res.text


def test_scanned_pdf_triggers_ocr_fallback():
    blank_pdf = create_blank_pdf()
    mock_ocr = MockOcrEngine(stub_text="Extracted text from scanned document")

    res = process_document(blank_pdf, "scanned_document.pdf", ocr_engine=mock_ocr)

    assert res.source_type == "scanned_pdf"
    assert res.used_ocr is True
    assert res.text == "Extracted text from scanned document"
    assert res.physical_pages == 1


def test_image_routes_to_ocr():
    dummy_image_bytes = b"\x89PNG\r\n\x1a\nfakeimagedata"
    mock_ocr = MockOcrEngine(stub_text="Extracted text from image")

    res = process_document(dummy_image_bytes, "image.png", ocr_engine=mock_ocr)

    assert res.source_type == "image"
    assert res.used_ocr is True
    assert res.text == "Extracted text from image"


def test_unsupported_file_extension():
    dummy_data_bytes = b"dummy data"
    try:
        process_document(dummy_data_bytes, "unsupported_file.xyz")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "Unsupported file format" in str(e)


# ---------------------------------------------------------------------------
# New: per-page hybrid routing tests
# ---------------------------------------------------------------------------


def test_hybrid_pdf_page1_digital_page2_image_page3_scan():
    """Page 1 clean digital (local), Page 2 digital+stamp image (OCR),
    Page 3 flattened scan / blank (OCR)."""
    pdf_bytes = _build_pdf(
        [
            {
                "text": "Page one digital text with plenty of characters to exceed the threshold",
                "has_image": False,
            },
            {
                "text": "Page two digital text but with an embedded stamp image present",
                "has_image": True,
            },
            {"text": "", "has_image": False},  # blank = scanned
        ]
    )
    mock_ocr = MockOcrEngine(
        stub_text="OCR extracted page text",
        stub_images=1,
        stub_signatures=1,
        stub_confidence=0.88,
    )

    res = process_document(pdf_bytes, "hybrid.pdf", ocr_engine=mock_ocr)

    assert res.physical_pages == 3
    assert res.used_ocr is True
    assert res.source_type == "hybrid_pdf"
    assert len(res.pages) == 3

    # Page 1: local pypdf extraction
    p1 = res.pages[0]
    assert isinstance(p1, PageResult)
    assert p1.page_number == 1
    assert p1.used_ocr is False
    assert p1.source_type == "digital_pdf"
    assert p1.image_count == 0
    assert p1.confidence == 1.0
    assert len(p1.text) >= 50

    # Page 2: routed to OCR because it has an embedded image
    p2 = res.pages[1]
    assert p2.page_number == 2
    assert p2.used_ocr is True
    assert p2.source_type == "scanned_pdf"
    # Mock reports 1 image; also the page itself had 1 image
    assert p2.image_count >= 1
    assert p2.signature_count == 1
    assert p2.confidence == 0.88

    # Page 3: routed to OCR because text < threshold (blank)
    p3 = res.pages[2]
    assert p3.page_number == 3
    assert p3.used_ocr is True

    # Aggregated text contains both local and OCR text
    assert "Page one" in res.text
    assert "OCR extracted page text" in res.text


def test_all_digital_pdf_no_ocr():
    """All pages clean digital — no OCR calls at all."""
    pdf_bytes = _build_pdf(
        [
            {
                "text": "First page of digital text with enough characters to pass threshold",
                "has_image": False,
            },
            {
                "text": "Second page of digital text also with enough characters to pass",
                "has_image": False,
            },
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="SHOULD NOT BE CALLED")

    res = process_document(pdf_bytes, "digital.pdf", ocr_engine=mock_ocr)

    assert res.source_type == "digital_pdf"
    assert res.used_ocr is False
    assert all(not p.used_ocr for p in res.pages)
    assert "SHOULD NOT BE CALLED" not in res.text


def test_all_scanned_pdf_uses_ocr():
    """All pages blank — everything routed to OCR."""
    pdf_bytes = _build_pdf(
        [
            {"text": "", "has_image": False},
            {"text": "", "has_image": False},
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="Scanned page content")

    res = process_document(pdf_bytes, "scanned.pdf", ocr_engine=mock_ocr)

    assert res.source_type == "scanned_pdf"
    assert res.used_ocr is True
    assert all(p.used_ocr for p in res.pages)
    assert res.physical_pages == 2


def test_page_below_threshold_routes_to_ocr():
    """A page with text but < 50 chars should still go to OCR."""
    pdf_bytes = _build_pdf(
        [
            {"text": "Short", "has_image": False},  # only 5 chars
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="OCR fallback for short page")

    res = process_document(pdf_bytes, "short.pdf", ocr_engine=mock_ocr)

    assert res.pages[0].used_ocr is True
    assert res.pages[0].text == "OCR fallback for short page"


def test_page_exactly_at_threshold_no_image_uses_local():
    """Exactly 50 characters with no images should use local extraction."""
    text_50 = "x" * 50
    pdf_bytes = _build_pdf([{"text": text_50, "has_image": False}])
    mock_ocr = MockOcrEngine(stub_text="SHOULD NOT BE CALLED")

    res = process_document(pdf_bytes, "exact.pdf", ocr_engine=mock_ocr)

    assert res.pages[0].used_ocr is False
    assert res.pages[0].source_type == "digital_pdf"


def test_page_with_image_but_enough_text_still_routes_to_ocr():
    """Even with >= 50 chars, if the page has images, route to OCR."""
    pdf_bytes = _build_pdf(
        [
            {
                "text": "Digital page with plenty of text but also an embedded stamp image",
                "has_image": True,
            },
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="OCR text for stamped page", stub_images=1)

    res = process_document(pdf_bytes, "stamped.pdf", ocr_engine=mock_ocr)

    assert res.pages[0].used_ocr is True
    assert res.pages[0].image_count >= 1


def test_extraction_result_text_property_aggregates_pages():
    """The .text property should join per-page texts."""
    pdf_bytes = _build_pdf(
        [
            {
                "text": "Alpha page text content here for testing purposes ok",
                "has_image": False,
            },
            {"text": "", "has_image": False},
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="Beta OCR page")

    res = process_document(pdf_bytes, "agg.pdf", ocr_engine=mock_ocr)

    assert "Alpha" in res.text
    assert "Beta OCR page" in res.text


# ---------------------------------------------------------------------------
# Per-page stamp buffer derivation
# ---------------------------------------------------------------------------


def test_page_without_annotations_has_zero_stamp_buffer():
    pdf_bytes = _build_pdf(
        [
            {
                "text": "Clean digital page with enough text to pass threshold",
                "has_image": False,
            },
        ]
    )
    res = process_document(pdf_bytes, "clean.pdf")
    assert res.pages[0].stamp_buffer_chars == 0
    assert res.pages[0].has_annotations is False
    assert res.total_stamp_buffer_chars == 0
    assert res.annotated_page_count == 0
    assert res.per_page_stamp_buffers == [0]


def test_page_with_image_gets_stamp_buffer():
    pdf_bytes = _build_pdf(
        [
            {
                "text": "Digital page with text and an embedded stamp image",
                "has_image": True,
            },
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="OCR text", stub_images=1)
    res = process_document(pdf_bytes, "stamped.pdf", ocr_engine=mock_ocr)

    assert res.pages[0].has_annotations is True
    assert res.pages[0].stamp_buffer_chars == 250
    assert res.total_stamp_buffer_chars == 250
    assert res.annotated_page_count == 1


def test_hybrid_pdf_per_page_buffers():
    """Page 1 clean (0), Page 2 with stamp image (250), Page 3 blank scan (0)."""
    pdf_bytes = _build_pdf(
        [
            {
                "text": "Page one digital text with plenty of characters to exceed the threshold",
                "has_image": False,
            },
            {
                "text": "Page two digital text but with an embedded stamp image present",
                "has_image": True,
            },
            {"text": "", "has_image": False},
        ]
    )
    mock_ocr = MockOcrEngine(stub_text="OCR text", stub_images=1, stub_signatures=1)
    res = process_document(pdf_bytes, "hybrid.pdf", ocr_engine=mock_ocr)

    assert res.per_page_stamp_buffers == [0, 250, 250]
    assert res.total_stamp_buffer_chars == 500
    assert res.annotated_page_count == 2


def test_ocr_detected_signature_also_triggers_buffer():
    """Even without a page image, OCR-detected signatures should trigger buffer."""
    pdf_bytes = _build_pdf([{"text": "", "has_image": False}])
    mock_ocr = MockOcrEngine(
        stub_text="Scanned page with signature",
        stub_signatures=1,
    )
    res = process_document(pdf_bytes, "signed.pdf", ocr_engine=mock_ocr)

    assert res.pages[0].signature_count == 1
    assert res.pages[0].has_annotations is True
    assert res.pages[0].stamp_buffer_chars == 250
