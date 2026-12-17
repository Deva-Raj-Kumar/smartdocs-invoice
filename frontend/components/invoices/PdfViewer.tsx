"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, FileText, Hash } from "lucide-react";
import { getInvoicePagePreviewUrl, getInvoicePdfFileUrl } from "@/lib/api";
import { formatBytes } from "@/lib/utils";
import type { InvoiceDocumentItem } from "@/types/invoice";

interface PdfViewerProps {
  invoiceId: number;
  documents: InvoiceDocumentItem[];
}

export function PdfViewer({ invoiceId, documents }: PdfViewerProps) {
  const doc = documents[0];
  const totalPages = Math.max(1, doc?.page_count ?? 1);
  const [page, setPage] = useState(1);
  const [imgError, setImgError] = useState(false);

  if (!doc) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
        No PDF document attached to this invoice.
      </div>
    );
  }

  const previewUrl = getInvoicePagePreviewUrl(invoiceId, page);
  const rawPdfUrl = getInvoicePdfFileUrl(invoiceId);

  return (
    <section
      aria-label="Original PDF document viewer"
      className="flex flex-col rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      {/* Document Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2 min-w-0">
          <FileText className="h-4 w-4 shrink-0 text-blue-600" aria-hidden="true" />
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-slate-900">
              {doc.original_filename}
            </p>
            <p className="text-[11px] text-slate-500">
              {formatBytes(doc.file_size)} &bull; {totalPages} page
              {totalPages === 1 ? "" : "s"}
            </p>
          </div>
        </div>

        <a
          href={rawPdfUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          Open PDF
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
        </a>
      </div>

      {/* Page Navigation Bar */}
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50 px-4 py-2 text-xs">
        <button
          type="button"
          onClick={() => {
            setImgError(false);
            setPage((p) => Math.max(1, p - 1));
          }}
          disabled={page <= 1}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
        >
          <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Previous
        </button>

        <span className="font-semibold text-slate-700">
          Page {page} of {totalPages}
        </span>

        <button
          type="button"
          onClick={() => {
            setImgError(false);
            setPage((p) => Math.min(totalPages, p + 1));
          }}
          disabled={page >= totalPages}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
        >
          Next
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      </div>

      {/* Rendered PDF Page Preview */}
      <div className="flex min-h-[460px] items-center justify-center bg-slate-100 p-4">
        {imgError ? (
          <div className="text-center text-xs text-slate-600">
            <p>Unable to load page preview image.</p>
            <a
              href={rawPdfUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 inline-block font-semibold text-blue-600 hover:underline"
            >
              Open original PDF directly
            </a>
          </div>
        ) : (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={previewUrl}
            alt={`Invoice ${doc.original_filename} page ${page}`}
            onError={() => setImgError(true)}
            className="max-h-[720px] w-auto rounded border border-slate-300 bg-white shadow"
          />
        )}
      </div>

      {/* SHA-256 Digest */}
      <div className="flex items-center gap-1.5 border-t border-slate-100 px-4 py-2.5 text-[11px] text-slate-500">
        <Hash className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
        <span className="truncate font-mono" title={doc.sha256_hash}>
          SHA-256: {doc.sha256_hash}
        </span>
      </div>
    </section>
  );
}
