import io

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_quote_file_txt_success():
    sample_text = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    files = {"file": ("test_doc.txt", io.BytesIO(sample_text), "text/plain")}

    response = client.post("/api/v1/quote/file", files=files)

    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "test_doc.txt"
    assert data["source_type"] == "text"
    assert data["used_ocr"] is False
    assert data["sworn_page_count"] == 1
    assert data["raw_character_count"] == len(sample_text)


def test_quote_rejects_empty_file():
    files = {"file": ("empty.txt", io.BytesIO(b""), "text/plain")}

    response = client.post("/api/v1/quote/file", files=files)

    assert response.status_code == 400
    assert "Uploaded file is empty." in response.json()["detail"]


def test_quote_rejects_unsupported_file_extension():
    files = {
        "file": ("test.exe", io.BytesIO(b"dummy data"), "application/octet-stream")
    }

    response = client.post("/api/v1/quote/file", files=files)

    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


def test_quote_response_includes_per_page_stamp_fields():
    sample_text = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    files = {"file": ("test_doc.txt", io.BytesIO(sample_text), "text/plain")}

    response = client.post("/api/v1/quote/file", files=files)

    assert response.status_code == 200
    data = response.json()
    assert "stamp_buffer_chars" in data
    assert "annotated_page_count" in data
    assert "per_page_stamp_buffers" in data
    assert "pages" in data
    assert data["stamp_buffer_chars"] == 0
    assert data["annotated_page_count"] == 0
    assert data["per_page_stamp_buffers"] == [0]
    assert len(data["pages"]) == 1
    assert data["pages"][0]["page_number"] == 1
    assert data["pages"][0]["used_ocr"] is False


def test_quote_manual_stamp_override_applies_buffer():
    sample_text = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    files = {"file": ("test_doc.txt", io.BytesIO(sample_text), "text/plain")}
    data_form = {"has_stamps": "true"}

    response = client.post("/api/v1/quote/file", files=files, data=data_form)

    assert response.status_code == 200
    data = response.json()
    # Manual override forces one standard 250-char buffer even though no
    # annotations were detected in the text file.
    assert data["stamp_buffer_chars"] == 250


def test_quote_default_delivery_tier_is_qes_pdf():
    sample_text = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    files = {"file": ("test_doc.txt", io.BytesIO(sample_text), "text/plain")}

    response = client.post("/api/v1/quote/file", files=files)

    assert response.status_code == 200
    data = response.json()
    assert data["delivery_tier"] == "qes_pdf"
    assert data["shipping_fee"] == 0.0
    assert len(data["legal_warnings"]) >= 1


def test_quote_paper_from_scan_delivery_tier():
    sample_text = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    files = {"file": ("test_doc.txt", io.BytesIO(sample_text), "text/plain")}
    form = {"delivery_tier": "paper_from_scan"}

    response = client.post("/api/v1/quote/file", files=files, data=form)

    assert response.status_code == 200
    data = response.json()
    assert data["delivery_tier"] == "paper_from_scan"
    assert data["shipping_fee"] == 25.0
    assert any("kopii" in w for w in data["legal_warnings"])


def test_quote_paper_from_original_delivery_tier():
    sample_text = b"Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    files = {"file": ("test_doc.txt", io.BytesIO(sample_text), "text/plain")}
    form = {"delivery_tier": "paper_from_original"}

    response = client.post("/api/v1/quote/file", files=files, data=form)

    assert response.status_code == 200
    data = response.json()
    assert data["delivery_tier"] == "paper_from_original"
    assert data["shipping_fee"] == 25.0
    assert any("physical original" in w for w in data["legal_warnings"])
