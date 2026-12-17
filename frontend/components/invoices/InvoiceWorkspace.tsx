"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  CopyCheck,
  Edit3,
  Loader2,
  Save,
  XCircle,
} from "lucide-react";
import { PdfViewer } from "@/components/invoices/PdfViewer";
import { ReviewPanel } from "@/components/reviews/ReviewPanel";
import { ConfidenceBadge, StatusBadge } from "@/components/ui/StatusBadge";
import {
  ApiError,
  getInvoiceDetail,
  patchInvoiceFields,
  resolveDuplicate,
} from "@/lib/api";
import { formatCurrency, formatDateTime, formatLabel } from "@/lib/utils";
import type { ExtractedFieldItem, InvoiceDetail } from "@/types/invoice";

export function InvoiceWorkspace({ invoiceId }: { invoiceId: number }) {
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editingField, setEditingField] = useState<string | null>(null);
  const [editValue, setEditValue] = useState<string>("");
  const [savingField, setSavingField] = useState(false);
  const [fieldActionError, setFieldActionError] = useState<string | null>(null);
  const [resolvingDupId, setResolvingDupId] = useState<number | null>(null);

  const loadInvoice = useCallback(async () => {
    try {
      const data = await getInvoiceDetail(invoiceId);
      setInvoice(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load invoice.");
    } finally {
      setLoading(false);
    }
  }, [invoiceId]);

  useEffect(() => {
    loadInvoice();
  }, [loadInvoice]);

  const startEdit = (field: ExtractedFieldItem) => {
    setEditingField(field.field_name);
    setEditValue(field.corrected_value ?? field.extracted_value ?? "");
    setFieldActionError(null);
  };

  const saveCorrection = async (fieldName: string, verifyOnly: boolean) => {
    setSavingField(true);
    setFieldActionError(null);
    try {
      const updated = await patchInvoiceFields(invoiceId, [
        {
          field_name: fieldName,
          corrected_value: verifyOnly ? null : editValue,
          verify: true,
        },
      ]);
      setInvoice(updated);
      setEditingField(null);
    } catch (err) {
      setFieldActionError(
        err instanceof ApiError ? err.message : "Failed to update extracted field."
      );
    } finally {
      setSavingField(false);
    }
  };

  const handleDuplicateResolve = async (
    duplicateId: number,
    resolution: "confirmed_duplicate" | "not_duplicate"
  ) => {
    setResolvingDupId(duplicateId);
    setFieldActionError(null);
    try {
      await resolveDuplicate(duplicateId, { resolution });
      await loadInvoice();
    } catch (err) {
      setFieldActionError(
        err instanceof ApiError ? err.message : "Failed to resolve duplicate warning."
      );
    } finally {
      setResolvingDupId(null);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-20 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
        Loading invoice review workspace...
      </div>
    );
  }

  if (error || !invoice) {
    return (
      <div
        role="alert"
        className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-5 text-sm font-medium text-red-800"
      >
        <AlertCircle className="h-5 w-5 shrink-0 text-red-600" aria-hidden="true" />
        <span>{error ?? "Invoice not found."}</span>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link
            href="/invoices"
            className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Invoices
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-slate-900">
              {invoice.invoice_number || `Invoice #${invoice.id}`}
            </h1>
            <StatusBadge value={invoice.extraction_status} />
            <StatusBadge value={invoice.review_status} />
          </div>
          <p className="text-xs text-slate-500">
            Supplier: {invoice.vendor_name || invoice.extracted_vendor_name || "Unknown"} &bull;{" "}
            Uploaded {formatDateTime(invoice.created_at)}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-right shadow-sm">
          <span className="block text-[11px] font-medium uppercase tracking-wider text-slate-500">
            Extracted Total
          </span>
          <span className="text-xl font-bold tabular-nums text-slate-900">
            {formatCurrency(invoice.total_amount, invoice.currency)}
          </span>
        </div>
      </div>

      {invoice.extraction_status === "failed" && invoice.latest_extraction_run && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" aria-hidden="true" />
          <div>
            <p className="font-semibold">Automated Extraction Failed</p>
            <p className="mt-0.5 text-xs">
              {invoice.latest_extraction_run.error_message ||
                "Unable to extract structured invoice fields."}
            </p>
          </div>
        </div>
      )}

      {fieldActionError && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs font-medium text-red-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
          <span>{fieldActionError}</span>
        </div>
      )}

      {/* Two-Column Verification Workspace */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* LEFT COLUMN: Original PDF Document Viewer */}
        <div className="lg:col-span-5 space-y-4">
          <PdfViewer invoiceId={invoice.id} documents={invoice.documents} />

          {invoice.latest_extraction_run && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs shadow-sm space-y-1.5">
              <h2 className="font-bold text-slate-900">Extraction Telemetry</h2>
              <div className="flex justify-between text-slate-600">
                <span>Method</span>
                <span className="font-semibold text-slate-900">
                  {formatLabel(invoice.latest_extraction_run.extraction_method)}
                </span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Provider / Model</span>
                <span className="font-semibold text-slate-900">
                  {invoice.latest_extraction_run.provider} /{" "}
                  {invoice.latest_extraction_run.model_name}
                </span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Processing Time</span>
                <span className="font-semibold text-slate-900">
                  {invoice.latest_extraction_run.processing_time_ms ?? "—"} ms
                </span>
              </div>
            </div>
          )}
        </div>

        {/* RIGHT COLUMN: Extracted Fields, Line Items, Taxes, Validations, Duplicates, Review */}
        <div className="lg:col-span-7 space-y-6">
          {/* Duplicate Warnings */}
          {invoice.duplicate_matches.length > 0 && (
            <section className="rounded-xl border border-amber-300 bg-amber-50/80 p-5 shadow-sm space-y-3">
              <div className="flex items-center gap-2 text-amber-900">
                <CopyCheck className="h-5 w-5 text-amber-700" aria-hidden="true" />
                <h2 className="text-sm font-bold">
                  Potential Duplicate Warning ({invoice.duplicate_matches.length})
                </h2>
              </div>

              <div className="space-y-3">
                {invoice.duplicate_matches.map((dup) => (
                  <div
                    key={dup.id}
                    className="rounded-lg border border-amber-200 bg-white p-3.5 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-bold text-slate-900">
                          Matched Invoice:{" "}
                          <Link
                            href={`/invoices/${dup.matched_invoice_id}`}
                            className="text-blue-600 hover:underline"
                          >
                            {dup.matched_invoice_number || `#${dup.matched_invoice_id}`}
                          </Link>
                        </span>
                        <span className="ml-2 text-slate-500">
                          ({dup.matched_vendor_name || "Unknown vendor"})
                        </span>
                      </div>
                      <StatusBadge value={dup.review_status} />
                    </div>

                    <p className="text-slate-600">
                      Rule: <strong>{formatLabel(dup.match_type)}</strong> &bull; Match
                      score: <strong>{dup.similarity_score ?? "—"}%</strong> &bull; Amount:{" "}
                      <strong>
                        {formatCurrency(dup.matched_total_amount, invoice.currency)}
                      </strong>
                    </p>

                    {dup.review_status === "pending" && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <button
                          type="button"
                          disabled={resolvingDupId === dup.id}
                          onClick={() =>
                            handleDuplicateResolve(dup.id, "confirmed_duplicate")
                          }
                          className="rounded-md bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                        >
                          Confirm Duplicate
                        </button>
                        <button
                          type="button"
                          disabled={resolvingDupId === dup.id}
                          onClick={() => handleDuplicateResolve(dup.id, "not_duplicate")}
                          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          Dismiss Warning (Not Duplicate)
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Vendor Summary */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-bold text-slate-900">Vendor & Header Summary</h2>
            <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
              <div className="rounded-lg bg-slate-50 p-3">
                <span className="text-slate-500">Supplier</span>
                <p className="mt-0.5 font-semibold text-slate-900">
                  {invoice.vendor?.vendor_name ||
                    invoice.extracted_vendor_name ||
                    "Unidentified Supplier"}
                </p>
                {invoice.vendor?.tax_registration_number && (
                  <p className="mt-0.5 text-slate-500">
                    Tax ID: {invoice.vendor.tax_registration_number}
                  </p>
                )}
              </div>
              <div className="rounded-lg bg-slate-50 p-3 space-y-0.5">
                <div className="flex justify-between">
                  <span className="text-slate-500">Subtotal</span>
                  <span className="font-medium text-slate-900">
                    {formatCurrency(invoice.subtotal, invoice.currency)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Tax</span>
                  <span className="font-medium text-slate-900">
                    {formatCurrency(invoice.tax_amount, invoice.currency)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Discount</span>
                  <span className="font-medium text-slate-900">
                    {formatCurrency(invoice.discount_amount, invoice.currency)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-slate-200 pt-1 font-bold text-slate-900">
                  <span>Total</span>
                  <span>{formatCurrency(invoice.total_amount, invoice.currency)}</span>
                </div>
              </div>
            </div>
          </section>

          {/* Extracted Fields with Confidence & Inline Correction */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-bold text-slate-900">
                Extracted Fields, Evidence & Corrections
              </h2>
              <span className="text-[11px] text-slate-500">
                Original AI values are retained alongside human edits
              </span>
            </div>

            {invoice.extracted_fields.length === 0 ? (
              <p className="mt-4 text-xs text-slate-500">
                No extracted fields available.
              </p>
            ) : (
              <div className="mt-3 divide-y divide-slate-100">
                {invoice.extracted_fields.map((fld) => {
                  const isEditing = editingField === fld.field_name;
                  const activeValue = fld.corrected_value ?? fld.extracted_value;

                  return (
                    <div key={fld.id} className="py-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-800">
                            {formatLabel(fld.field_name)}
                          </span>
                          <ConfidenceBadge label={fld.confidence_label} />
                          <StatusBadge value={fld.verification_status} />
                        </div>

                        {!isEditing && (
                          <div className="flex items-center gap-1.5">
                            {fld.verification_status !== "verified" && (
                              <button
                                type="button"
                                disabled={savingField}
                                onClick={() => saveCorrection(fld.field_name, true)}
                                className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] font-semibold text-emerald-700 hover:bg-emerald-100"
                              >
                                <Check className="h-3 w-3" aria-hidden="true" />
                                Verify
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => startEdit(fld)}
                              className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                            >
                              <Edit3 className="h-3 w-3" aria-hidden="true" />
                              Edit
                            </button>
                          </div>
                        )}
                      </div>

                      {isEditing ? (
                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          <input
                            type="text"
                            value={editValue}
                            onChange={(e) => setEditValue(e.target.value)}
                            className="flex-1 rounded-lg border border-blue-400 px-3 py-1.5 text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-100"
                          />
                          <button
                            type="button"
                            disabled={savingField}
                            onClick={() => saveCorrection(fld.field_name, false)}
                            className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                          >
                            <Save className="h-3.5 w-3.5" aria-hidden="true" />
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingField(null)}
                            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <div className="mt-1 space-y-0.5">
                          <p className="font-medium text-slate-900">
                            Value:{" "}
                            {activeValue ? (
                              <span>{activeValue}</span>
                            ) : (
                              <span className="italic text-red-600">Missing</span>
                            )}
                          </p>
                          {fld.corrected_value !== null &&
                            fld.corrected_value !== fld.extracted_value && (
                              <p className="text-[11px] text-slate-500">
                                Original AI value: {fld.extracted_value ?? "None"}
                              </p>
                            )}
                          {fld.source_text && (
                            <p className="text-[11px] text-slate-500">
                              Evidence (Page {fld.source_page ?? "?"}): &ldquo;
                              {fld.source_text}&rdquo;
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Line Items & Taxes */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <h2 className="text-sm font-bold text-slate-900">
              Line Items ({invoice.line_items.length}) & Tax Breakdown
            </h2>

            {invoice.line_items.length === 0 ? (
              <p className="text-xs text-slate-500">No line items extracted.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="pb-2 font-semibold">#</th>
                      <th className="pb-2 font-semibold">Description</th>
                      <th className="pb-2 font-semibold text-right">Qty</th>
                      <th className="pb-2 font-semibold text-right">Unit Price</th>
                      <th className="pb-2 font-semibold text-right">Tax</th>
                      <th className="pb-2 font-semibold text-right">Line Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {invoice.line_items.map((item) => (
                      <tr key={item.id}>
                        <td className="py-2 text-slate-500">{item.line_number}</td>
                        <td className="py-2 font-medium text-slate-900">
                          {item.item_description}
                        </td>
                        <td className="py-2 text-right tabular-nums text-slate-700">
                          {item.quantity}
                        </td>
                        <td className="py-2 text-right tabular-nums text-slate-700">
                          {formatCurrency(item.unit_price, invoice.currency)}
                        </td>
                        <td className="py-2 text-right tabular-nums text-slate-700">
                          {formatCurrency(item.tax_amount, invoice.currency)}
                        </td>
                        <td className="py-2 text-right font-semibold tabular-nums text-slate-900">
                          {formatCurrency(item.line_total, invoice.currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {invoice.taxes.length > 0 && (
              <div className="border-t border-slate-100 pt-3">
                <h3 className="text-xs font-semibold text-slate-700">Tax Breakdown</h3>
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  {invoice.taxes.map((tx) => (
                    <div
                      key={tx.id}
                      className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs"
                    >
                      <span className="font-medium text-slate-700">
                        {tx.tax_name} ({tx.tax_rate ?? "—"}%)
                      </span>
                      <span className="font-bold text-slate-900">
                        {formatCurrency(tx.tax_amount, invoice.currency)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>

          {/* Deterministic Validation Results */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-bold text-slate-900">
              Deterministic Validation Rules ({invoice.validation_results.length})
            </h2>
            <div className="mt-3 space-y-2">
              {invoice.validation_results.map((vr) => (
                <div
                  key={vr.id}
                  className={`rounded-lg border p-3 text-xs ${
                    vr.validation_status === "failed"
                      ? "border-red-200 bg-red-50/70"
                      : vr.validation_status === "needs_review"
                        ? "border-amber-200 bg-amber-50/70"
                        : "border-slate-100 bg-slate-50/70"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {vr.validation_status === "passed" ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                      ) : vr.validation_status === "needs_review" ? (
                        <AlertTriangle className="h-4 w-4 text-amber-600" aria-hidden="true" />
                      ) : (
                        <XCircle className="h-4 w-4 text-red-600" aria-hidden="true" />
                      )}
                      <span className="font-semibold text-slate-900">{vr.rule_name}</span>
                      <span className="font-mono text-[10px] text-slate-500">
                        {vr.rule_code}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge value={vr.severity} />
                      <StatusBadge value={vr.validation_status} />
                    </div>
                  </div>
                  <p className="mt-1 text-slate-700">{vr.message}</p>
                  {(vr.expected_value || vr.actual_value) && (
                    <p className="mt-1 text-[11px] text-slate-500">
                      Expected: <strong>{vr.expected_value ?? "—"}</strong> &bull;
                      Actual: <strong>{vr.actual_value ?? "—"}</strong>
                    </p>
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* Human Review Form */}
          <ReviewPanel
            invoiceId={invoice.id}
            currentReviewStatus={invoice.review_status}
            reviews={invoice.reviews}
            onUpdated={loadInvoice}
          />
        </div>
      </div>
    </div>
  );
}
