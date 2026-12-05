# AGENTS.md — Translatr

## 1. Project Overview
**Translatr** is a quote estimation, booking, and document processing platform for Polish sworn translators (*tłumacze przysięgli*) and their clients.

Unlike commercial translation platforms that bill per word or 1,800-character page, Polish sworn translations follow statutory rules under the *Ustawa o zawodzie tłumacza przysięgłego*:
- **Statutory Page Unit:** Exactly **1,125 characters including spaces** (`math.ceil(target_chars / 1125)`).
- **Mandatory Annotations:** Physical seals, stamps, signatures, and holograms must be explicitly described in brackets (e.g., `[Okrągła pieczęć urzędowa...]`), which count toward billable characters.
- **Certification Distinction (Art. 18):** Translators must certify whether a translation was made from a physical original or a scan/copy, and deliver either a wet-stamped paper document or an eIDAS Qualified Electronic Signature (QES) PDF.

**Core Product Strategy:**
1. **Channel 1 (Client Intake & Marketplace):** Frictionless, anonymous instant quoting -> 1-click translator confirmation -> BLIK/card checkout + InPost/QES delivery.
2. **Channel 2 (Translator Productivity / SaaS):** Automated pre-translated `.docx` drafts (formatted to PT TEPIS conventions) and statutory logbook (*Repertorium*) exports. **Do NOT build a custom browser-based rich-text transcription editor**; translators work in Microsoft Word / CAT tools.

---

## 2. Tech Stack & Development Commands

### Frontend (`/frontend` or root Next.js app)
- **Stack:** Next.js (App Router), React, TypeScript (strict), Tailwind CSS.
- **Dev:** `npm run dev`
- **Typecheck & Lint:** `npm run lint && npx tsc --noEmit`
- **Build:** `npm run build`

### Backend (`/backend`)
- **Stack:** Python 3.12+, FastAPI, Uvicorn, Pydantic v2, managed with `uv`.
- **Document & OCR:** `pypdf` (per-page digital text & embedded image check), migrating from `pypdfium2` + Google Cloud Vision to **Mistral OCR 4.1 (`mistral-ocr-latest`)**.
- **Planned Persistence & Async:** PostgreSQL (SQLModel / SQLAlchemy + Alembic), EU S3-compatible object storage, Resend (transactional email), Stripe (BLIK / Przelewy24 / Connect), FastAPI `BackgroundTasks` (scaling to ARQ/Redis), `python-docx`.
- **Dev:** `uv run uvicorn app.main:app --reload`
- **Tests:** `uv run pytest`
- **Lint/Format:** `uv run ruff check . && uv run ruff format --check .`

*(Note to agents: Always verify exact directory names and entrypoints in the repo before running commands.)*

---

## 3. Current State vs. Phased Roadmap

Agents must respect the current milestone scope and avoid prematurely building Milestone 3–4 infrastructure unless explicitly requested.

### Current State (Functional MVP — Milestone 1 Tasks 1–3 done)
- Stateless `/api/v1/quote/file` endpoint accepting PDFs, images (`.jpg`, `.png`, `.tiff`, `.bmp`), and `.txt` up to 10 MB.
- `extractor.py`: **Per-page hybrid routing** — `pypdf` local extraction only when `len(page_text) >= 50` AND `len(page.images) == 0`; otherwise the page is sent to the `OcrEngine` as a single-page PDF. Returns typed `ExtractionResult` with `pages: list[PageResult]` (text, image/signature/table counts, confidence, per-page `stamp_buffer_chars`). `pypdfium2` / `Pillow` removed from deps and core path.
- Protocol-decoupled `OcrEngine` with per-page `extract_page()` signature (`MockOcrEngine` for tests, `GoogleVisionEngine` kept as legacy).
- `pricing.py`: Deterministic statutory page calculation with language-pair expansion ratios, urgency multipliers (Standard/Priority/Express), **per-page stamp buffers** (250 chars per annotated page, summed; manual `has_stamps` override retained), **3-tier delivery selector** (`QES_PDF` / `PAPER_FROM_SCAN` / `PAPER_FROM_ORIGINAL`) with shipping fees and legal warnings, and 23% VAT.
- Next.js dashboard with drag-and-drop upload, language pair / urgency / stamps / **delivery tier** selectors, per-page breakdown, legal warning banners, and net/VAT/gross PLN breakdown. Backend Pydantic schemas and frontend TS types are in sync.
- 42 backend tests passing; `tsc --noEmit` and `eslint` clean.

### Milestone 1: Mistral OCR 4.1 & Statutory Intake UX (Immediate Priority)
- **NEXT TASK:** Implement `MistralOcrEngine` behind the existing `OcrEngine` `Protocol` using `mistral-ocr-latest` (EU-hosted, direct PDF ingestion up to 100 pages). Map Mistral's `signature` / `image` / `table` block detection into `PageResult` fields so per-page stamp buffers are fully OCR-driven (currently driven by `page.images` + mock stubs).
- ~~Refactor `extractor.py` to evaluate per page~~ ✅ done
- ~~Replace global `has_stamps` bool with per-page dynamic annotation buffers~~ ✅ done
- ~~Remove `pypdfium2` / `Pillow` rasterization from core OCR path~~ ✅ done
- ~~Add 3-Tier Statutory Delivery Selector~~ ✅ done

### Milestone 2: Persistence, Verification & Checkout
- Introduce PostgreSQL (SQLModel + Alembic) with extensible tables:
  - `regulatory_profiles` (country-specific billing rules: `chars_per_page`, `rounding_mode`, `vat_rate`, `currency`).
  - `translator_profiles` (Ministry of Justice `tp_number`, language pairs, rates, urgency multipliers, QES flag, city).
  - `quotes` & `orders` (immutable JSON pricing snapshots, OCR confidence summaries, delivery tier, state machine: `ESTIMATED -> PENDING_CONFIRMATION -> AWAITING_PAYMENT -> PAID -> FULFILLED`).
- Add EU S3 storage with server-side encryption, short-lived presigned URLs, and a **24-hour auto-delete lifecycle rule** for unconfirmed uploads.
- Build the **Estimate -> 1-Click Translator Confirm -> Pay** loop using Resend magic links (allowing translators to confirm or adjust page count before payment) and Stripe Checkout (BLIK, Przelewy24, cards) + InPost Paczkomat picker.

### Milestone 3: AI `.docx` Draft & *Repertorium* Bridge
- Move post-payment processing into async workers (`BackgroundTasks` -> ARQ/Redis).
- Feed Mistral OCR 4.1 structured Markdown/HTML tables and `signature`/`image` markers into an EU zero-retention LLM to generate PT TEPIS-compliant `.docx` drafts via `python-docx` (preserving tables, bracketed seal descriptions, and context-aware certification formulas).
- Generate downloadable Art. 17 *Repertorium* logbook exports (CSV/JSON) alongside every `.docx`.

### Milestone 4: Self-Serve Marketplace & Standalone Translator SaaS
- Translator self-serve onboarding (verified against Ministry of Justice `tp_number` register), availability toggles, and Stripe Connect split payouts.
- Programmatic SEO landing pages (by city, language pair, and document type).
- Standalone B2B SaaS mode allowing translators to process direct-client files through the OCR -> `.docx` + *Repertorium* pipeline on a monthly subscription.

---

## 4. Architectural Invariants & Coding Rules

### 1. Strict Protocol & Service Decoupling
- **Never** import vendor SDKs (`mistralai`, `google.cloud.vision`, `stripe`, `resend`) inside FastAPI route handlers or `pricing.py`.
- All OCR implementations must satisfy the `OcrEngine` Python `Protocol` and return a standardized internal `ExtractionResult` (containing per-page text, detected block metadata like `tables`/`signatures`/`images`, and confidence scores).
- Keep `MockOcrEngine` fully synchronized with `OcrEngine` changes so the entire test suite runs offline with zero API calls.

### 2. Deterministic Pricing & Financial Integrity
- **All pricing math must remain 100% deterministic in Python** (`pricing.py`). Never ask an LLM to calculate character counts, page rounding, or VAT.
- Preserve spaces and newlines when counting characters; apply expansion coefficients and stamp buffers before `math.ceil()`.
- When introducing database persistence, store monetary values using `Decimal` (or integer grosze/cents)—never binary `float`—and store an immutable JSON snapshot of the quote calculation on every order so future rate changes never mutate historical invoices.

### 3. Extensibility for Expansion (No Hardcoded Locale Assumptions)
- Even though MVP targets Poland (`1125` chars/page, `23%` VAT, `PLN`), design new schemas and pricing services to accept a `RegulatoryProfile` object rather than hardcoding Polish constants across the codebase. This keeps future expansion (e.g., Germany's 55-character standard lines or Czechia's 1,800-character pages) configuration-driven.
- Keep frontend copy structured for clean i18n (`en`, `pl`, `uk`, `de`).

### 4. RODO (GDPR) & Statutory Secrecy Guardrails
Uploaded legal documents contain Art. 9 GDPR sensitive data (PESEL numbers, criminal records, medical histories, civil acts).
- **Zero PII in Logs:** Never log raw extracted text, filenames containing client names, or request payloads containing document content. Log only anonymized IDs, page counts, character totals, latency, and error codes.
- **EU Data Residency Only:** All third-party OCR, LLM, database, and object storage clients must explicitly target EU endpoints with zero-data-retention / no-training settings enabled.
- **No Unbounded Disk/RAM Retention:** Enforce strict file size (10 MB) and page caps on synchronous endpoints. Never write uploaded files to uncleaned local temp directories; use in-memory streams for stateless quotes and EU S3 with 24-hour TTL for persisted leads.
- **Non-Binding Estimate Disclaimer:** Client-facing UI quotes before translator confirmation must always clearly indicate that the price is an automated estimate pending translator verification.

### 5. Async Safety in FastAPI
- Never run blocking CPU-bound PDF parsing or synchronous network SDK calls directly on the FastAPI event loop. Use `async` HTTP clients or wrap synchronous library calls (`pypdf`, `python-docx`) in `asyncio.to_thread()`.

---

## 5. Testing & Verification Standards

Before marking any task complete, agents must run linting, typechecks, and unit tests covering:
- **Statutory Boundary Edge Cases:** Verify exact `1125` characters = `1` page, `1126` characters = `2` pages, empty input handling, and VAT rounding accuracy.
- **Hybrid PDF Routing:** Test multi-page PDFs where Page 1 is digital text with no images (local `pypdf`) and Page 2 is either a scan or digital text containing an embedded stamp image (routed to `OcrEngine`).
- **Delivery Tier Logic:** Verify `QES_PDF`, `PAPER_FROM_SCAN`, and `PAPER_FROM_ORIGINAL` attach the correct shipping fee, legal warning flags, and certification metadata.
- **Contract Safety:** Verify backend Pydantic v2 response schemas match frontend TypeScript types with zero `any` escapes.