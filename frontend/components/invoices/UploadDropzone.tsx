"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  FileUp,
  Loader2,
  ShieldAlert,
} from "lucide-react";
import { ApiError, uploadInvoicePdf } from "@/lib/api";
import { formatBytes } from "@/lib/utils";

const MAX_BYTES = 10 * 1024 * 1024;

export function UploadDropzone() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const validateAndSelect = (file: File | null) => {
    setError(null);
    setStatusMessage(null);
    if (!file) return;

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF (.pdf) invoice files are supported.");
      setSelectedFile(null);
      return;
    }
    if (file.size === 0) {
      setError("Selected PDF file is empty.");
      setSelectedFile(null);
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("File exceeds the 10 MB maximum upload size limit.");
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError("Please select a PDF invoice file first.");
      return;
    }

    setUploading(true);
    setProgress(0);
    setError(null);
    setStatusMessage("Uploading PDF to verification server...");

    try {
      const result = await uploadInvoicePdf(selectedFile, (pct) => {
        setProgress(pct);
        if (pct >= 100) {
          setStatusMessage(
            "Running PyMuPDF / Tesseract OCR, Gemini extraction, validation, and duplicate checks..."
          );
        }
      });
      setStatusMessage("Extraction pipeline completed. Redirecting to review workspace...");
      router.push(`/invoices/${result.id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Upload or extraction failed unexpectedly."
      );
      setStatusMessage(null);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Upload Supplier Invoice
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload a digital or scanned PDF invoice (max 10 MB, 20 pages) to extract
          structured fields, verify totals, and check for duplicate submissions.
        </p>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-start gap-2.5">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
        <span>
          Uploaded documents are processed with PyMuPDF / Tesseract OCR and Google Gemini
          for structured field extraction. AI output is never treated as payment
          authorization.
        </span>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            validateAndSelect(e.dataTransfer.files?.[0] ?? null);
          }}
          onClick={() => inputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition ${
            dragging
              ? "border-blue-500 bg-blue-50/70"
              : "border-slate-300 bg-slate-50/60 hover:border-blue-400 hover:bg-blue-50/30"
          }`}
        >
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-blue-100 text-blue-600">
            <FileUp className="h-6 w-6" aria-hidden="true" />
          </span>
          <p className="mt-3 text-sm font-semibold text-slate-900">
            Drag & drop your PDF invoice here, or click to browse
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Supports digital PDFs and scanned PDFs &bull; Maximum 10 MB &bull; Up to 20 pages
          </p>
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            onChange={(e) => validateAndSelect(e.target.files?.[0] ?? null)}
          />
        </div>

        {selectedFile && (
          <div className="mt-4 flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
            <div className="flex items-center gap-2.5">
              <FileText className="h-4 w-4 text-blue-600" aria-hidden="true" />
              <div>
                <p className="font-semibold text-slate-900">{selectedFile.name}</p>
                <p className="text-xs text-slate-500">{formatBytes(selectedFile.size)}</p>
              </div>
            </div>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
          </div>
        )}

        {uploading && (
          <div className="mt-4 space-y-2">
            <div className="flex items-center justify-between text-xs font-medium text-slate-600">
              <span className="inline-flex items-center gap-1.5">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" aria-hidden="true" />
                {statusMessage}
              </span>
              <span className="tabular-nums">{progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-blue-600 transition-all"
                style={{ width: `${Math.max(progress, 8)}%` }}
              />
            </div>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <div className="mt-6 flex justify-end">
          <button
            type="button"
            disabled={!selectedFile || uploading}
            onClick={handleUpload}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {uploading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Processing Invoice...
              </>
            ) : (
              <>
                <FileUp className="h-4 w-4" aria-hidden="true" />
                Upload & Extract Invoice
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
