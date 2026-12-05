"use client";

import React, { useState, ChangeEvent, DragEvent } from "react";

type DeliveryTier = "qes_pdf" | "paper_from_scan" | "paper_from_original";

interface PageBreakdown {
  page_number: number;
  used_ocr: boolean;
  source_type: string;
  character_count: number;
  image_count: number;
  signature_count: number;
  table_count: number;
  stamp_buffer_chars: number;
  confidence: number;
}

interface FileQuoteResponse {
  filename: string;
  source_type: string;
  used_ocr: boolean;
  physical_pages: number;
  raw_character_count: number;
  adjusted_character_count: number;
  sworn_page_count: number;
  word_count: number;
  base_rate_per_page: number;
  urgency_multiplier: number;
  net_total: number;
  vat_amount: number;
  gross_total: number;
  estimated_working_days: number;
  is_empty: boolean;
  stamp_buffer_chars: number;
  annotated_page_count: number;
  per_page_stamp_buffers: number[];
  pages: PageBreakdown[];
  delivery_tier: DeliveryTier;
  shipping_fee: number;
  legal_warnings: string[];
}

const DELIVERY_OPTIONS: { value: DeliveryTier; label: string; hint: string }[] = [
  {
    value: "qes_pdf",
    label: "QES PDF (Electronic)",
    hint: "Qualified Electronic Signature — no shipping",
  },
  {
    value: "paper_from_scan",
    label: "Paper from Scan/Copy",
    hint: "Shipped via InPost/courier — certified from scan",
  },
  {
    value: "paper_from_original",
    label: "Paper from Original",
    hint: "Shipped — requires physical original",
  },
];

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [languagePair, setLanguagePair] = useState<string>("en_to_pl");
  const [urgency, setUrgency] = useState<string>("standard");
  const [hasStamps, setHasStamps] = useState<boolean>(false);
  const [deliveryTier, setDeliveryTier] = useState<DeliveryTier>("qes_pdf");

  const [loading, setLoading] = useState<boolean>(false);
  const [result, setResult] = useState<FileQuoteResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
      setResult(null);
      setError(null);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setFile(e.dataTransfer.files[0]);
      setResult(null);
      setError(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;

    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("file", file);
    formData.append("language_pair", languagePair);
    formData.append("urgency", urgency);
    formData.append("has_stamps", String(hasStamps));
    formData.append("delivery_tier", deliveryTier);

    try {
      const response = await fetch("http://localhost:8000/api/v1/quote/file", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Failed to process quote.");
      }

      const data: FileQuoteResponse = await response.json();
      setResult(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "An unexpected error occurred.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center py-12 px-4 sm:px-6">
      <div className="w-full max-w-4xl space-y-8">

        {/* Header */}
        <div className="text-center space-y-2">
          <h1 className="text-4xl font-extrabold tracking-tight bg-gradient-to-r from-blue-400 to-indigo-300 bg-clip-text text-transparent">
            Translatr
          </h1>
          <p className="text-slate-400 text-sm sm:text-base">
            Instant statutory quote estimator for sworn translations (1,125 chars/page)
          </p>
        </div>

        {/* Form Controls */}
        <form onSubmit={handleSubmit} className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-xl space-y-6">

          {/* Drag & Drop Area */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleDrop}
            className="border-2 border-dashed border-slate-700 hover:border-indigo-500 transition-colors rounded-lg p-8 text-center cursor-pointer relative bg-slate-950/40"
          >
            <input
              type="file"
              onChange={handleFileChange}
              accept=".pdf,.png,.jpg,.jpeg,.txt"
              className="absolute inset-0 opacity-0 cursor-pointer"
            />
            <div className="space-y-2">
              <svg className="mx-auto h-10 w-10 text-slate-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
              <p className="text-sm font-medium text-slate-300">
                {file ? file.name : "Drop your document here or click to browse"}
              </p>
              <p className="text-xs text-slate-500">Supports PDF (digital or scanned), JPG, PNG, TXT up to 10MB</p>
            </div>
          </div>

          {/* Pricing Options Grid */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-2">

            {/* Language Pair */}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
                Language Pair
              </label>
              <select
                value={languagePair}
                onChange={(e) => setLanguagePair(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="en_to_pl">English → Polish (+12% exp.)</option>
                <option value="pl_to_en">Polish → English</option>
                <option value="de_to_pl">German → Polish</option>
                <option value="pl_to_de">Polish → German</option>
                <option value="other">Other Language</option>
              </select>
            </div>

            {/* Turnaround Urgency */}
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
                Turnaround Urgency
              </label>
              <select
                value={urgency}
                onChange={(e) => setUrgency(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="standard">Standard (3–5 Days)</option>
                <option value="priority">Urgent (48 Hours, +25%)</option>
                <option value="express">Express (24 Hours, +50%)</option>
              </select>
            </div>

            {/* Official Stamps / Seals Checkbox */}
            <div className="flex items-center space-x-3 pt-6 md:pt-7">
              <input
                type="checkbox"
                id="hasStamps"
                checked={hasStamps}
                onChange={(e) => setHasStamps(e.target.checked)}
                className="h-4 w-4 rounded border-slate-700 bg-slate-800 text-indigo-600 focus:ring-indigo-500 focus:ring-offset-slate-900 cursor-pointer"
              />
              <label htmlFor="hasStamps" className="text-sm text-slate-300 cursor-pointer select-none">
                Official seals / stamps (manual override)
              </label>
            </div>

          </div>

          {/* Delivery Tier Selector */}
          <div className="space-y-2 pt-2">
            <label className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
              Statutory Delivery Method
            </label>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {DELIVERY_OPTIONS.map((opt) => (
                <label
                  key={opt.value}
                  className={`cursor-pointer rounded-lg border p-3 transition-colors ${
                    deliveryTier === opt.value
                      ? "border-indigo-500 bg-indigo-950/40"
                      : "border-slate-700 bg-slate-800/50 hover:border-slate-600"
                  }`}
                >
                  <input
                    type="radio"
                    name="delivery_tier"
                    value={opt.value}
                    checked={deliveryTier === opt.value}
                    onChange={() => setDeliveryTier(opt.value)}
                    className="sr-only"
                  />
                  <p className="text-sm font-medium text-slate-200">{opt.label}</p>
                  <p className="text-xs text-slate-500 mt-1">{opt.hint}</p>
                </label>
              ))}
            </div>
          </div>

          {/* Submit Button */}
          <button
            type="submit"
            disabled={!file || loading}
            className="w-full py-3 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-800 disabled:text-slate-600 font-semibold text-white transition-all shadow-md focus:outline-none focus:ring-2 focus:ring-indigo-400"
          >
            {loading ? "Analyzing Document & Extracting Text..." : "Calculate Sworn Estimate"}
          </button>
        </form>

        {/* Error Notification */}
        {error && (
          <div className="bg-red-950/60 border border-red-800 text-red-300 p-4 rounded-lg text-sm">
            {error}
          </div>
        )}

        {/* Estimate Breakdown Results */}
        {result && (
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-2xl space-y-6">
            <div className="flex items-center justify-between border-b border-slate-800 pb-4">
              <div>
                <h3 className="text-lg font-bold text-slate-100">{result.filename}</h3>
                <p className="text-xs text-slate-400">
                  Type: <span className="text-slate-200 capitalize">{result.source_type.replace("_", " ")}</span> |
                  Physical Pages: <span className="text-slate-200">{result.physical_pages}</span> |
                  OCR Used: <span className="text-slate-200">{result.used_ocr ? "Yes" : "No (Digital Text)"}</span>
                </p>
              </div>
              <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-950 border border-emerald-800 text-emerald-400">
                Automated estimate — pending translator verification
              </span>
            </div>

            {/* Metric Cards Grid */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="bg-slate-950/50 p-4 rounded-lg border border-slate-800">
                <span className="text-xs text-slate-500 block">Raw Characters</span>
                <span className="text-2xl font-bold text-slate-200">{result.raw_character_count.toLocaleString()}</span>
              </div>
              <div className="bg-slate-950/50 p-4 rounded-lg border border-slate-800">
                <span className="text-xs text-slate-500 block">Adjusted Characters</span>
                <span className="text-2xl font-bold text-indigo-400">{result.adjusted_character_count.toLocaleString()}</span>
              </div>
              <div className="bg-slate-950/50 p-4 rounded-lg border border-slate-800">
                <span className="text-xs text-slate-500 block">Sworn Pages (1,125 chars)</span>
                <span className="text-2xl font-bold text-blue-400">{result.sworn_page_count}</span>
              </div>
              <div className="bg-slate-950/50 p-4 rounded-lg border border-slate-800">
                <span className="text-xs text-slate-500 block">Est. Turnaround</span>
                <span className="text-2xl font-bold text-amber-400">{result.estimated_working_days} Days</span>
              </div>
            </div>

            {/* Per-Page Breakdown */}
            {result.pages.length > 1 && (
              <div className="bg-slate-950/50 border border-slate-800 rounded-lg p-4">
                <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Per-Page Breakdown</p>
                <div className="space-y-1 text-xs">
                  {result.pages.map((p) => (
                    <div key={p.page_number} className="flex justify-between text-slate-400">
                      <span>Page {p.page_number} — {p.used_ocr ? "OCR" : "local"} ({p.character_count} chars)</span>
                      <span>{p.stamp_buffer_chars > 0 ? `+${p.stamp_buffer_chars} stamp buffer` : "no annotations"}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Legal Warnings */}
            {result.legal_warnings.length > 0 && (
              <div className="bg-amber-950/40 border border-amber-800/60 rounded-lg p-4 space-y-1">
                {result.legal_warnings.map((w, i) => (
                  <p key={i} className="text-xs text-amber-300">⚠ {w}</p>
                ))}
              </div>
            )}

            {/* Financial Summary */}
            <div className="bg-slate-950 border border-slate-800/80 rounded-lg p-5 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
              <div className="text-xs text-slate-400 space-y-1">
                <div>Base Rate: <span className="text-slate-200 font-medium">{result.base_rate_per_page.toFixed(2)} PLN / statutory page</span></div>
                <div>Urgency Multiplier: <span className="text-slate-200 font-medium">{result.urgency_multiplier}x</span></div>
                {result.stamp_buffer_chars > 0 && (
                  <div>Stamp Buffer: <span className="text-slate-200 font-medium">+{result.stamp_buffer_chars} chars ({result.annotated_page_count} annotated page{result.annotated_page_count !== 1 ? "s" : ""})</span></div>
                )}
                <div>Delivery: <span className="text-slate-200 font-medium capitalize">{result.delivery_tier.replace(/_/g, " ")}</span>
                  {result.shipping_fee > 0 && <span className="text-slate-200 font-medium"> (+{result.shipping_fee.toFixed(2)} PLN shipping)</span>}
                </div>
                <div>Net Subtotal: <span className="text-slate-200 font-medium">{result.net_total.toFixed(2)} PLN</span></div>
                <div>VAT (23%): <span className="text-slate-200 font-medium">{result.vat_amount.toFixed(2)} PLN</span></div>
              </div>

              <div className="text-left sm:text-right">
                <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider block">Estimated Total (Gross)</span>
                <span className="text-3xl font-black text-emerald-400">
                  {result.gross_total.toFixed(2)} <span className="text-lg font-bold">PLN</span>
                </span>
              </div>
            </div>

          </div>
        )}

      </div>
    </main>
  );
}
