"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  FileUp,
  Loader2,
  Search,
} from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError, getInvoices } from "@/lib/api";
import { formatCurrency, formatDateTime } from "@/lib/utils";
import type { InvoiceSummary } from "@/types/invoice";

export default function InvoicesPage() {
  const [items, setItems] = useState<InvoiceSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await getInvoices({
        limit: 50,
        search: search.trim() || undefined,
        review_status: reviewStatus || undefined,
      });
      setItems(resp.items);
      setTotal(resp.total);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load invoices.");
    } finally {
      setLoading(false);
    }
  }, [search, reviewStatus]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Invoices ({total})</h1>
          <p className="mt-1 text-sm text-slate-600">
            Search uploaded supplier invoices, inspect validation alerts, and open
            verification workspaces.
          </p>
        </div>
        <Link
          href="/invoices/upload"
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
        >
          <FileUp className="h-4 w-4" aria-hidden="true" />
          Upload Invoice
        </Link>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by invoice number or vendor name..."
            className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-blue-600 focus:outline-none"
          />
        </div>

        <select
          value={reviewStatus}
          onChange={(e) => setReviewStatus(e.target.value)}
          aria-label="Filter by review status"
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none"
        >
          <option value="">All Review Statuses</option>
          <option value="pending">Pending</option>
          <option value="ready_for_review">Ready for Review</option>
          <option value="under_review">Under Review</option>
          <option value="approved">Approved</option>
          <option value="on_hold">On Hold</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-16 text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
          Loading invoices...
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-500">
          No matching invoices found.
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr className="border-b border-slate-200">
                  <th className="px-4 py-3 font-semibold">Invoice #</th>
                  <th className="px-4 py-3 font-semibold">Vendor</th>
                  <th className="px-4 py-3 font-semibold">Date</th>
                  <th className="px-4 py-3 font-semibold text-right">Amount</th>
                  <th className="px-4 py-3 font-semibold">Extraction</th>
                  <th className="px-4 py-3 font-semibold">Warnings</th>
                  <th className="px-4 py-3 font-semibold">Review Status</th>
                  <th className="px-4 py-3 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-slate-900">
                      {inv.invoice_number || `INV-#${inv.id}`}
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {inv.vendor_name || inv.extracted_vendor_name || "Unknown"}
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {inv.invoice_date || formatDateTime(inv.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums text-slate-900">
                      {formatCurrency(inv.total_amount, inv.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.extraction_status} />
                    </td>
                    <td className="px-4 py-3">
                      {inv.warning_count > 0 || inv.duplicate_count > 0 ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-amber-700">
                          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                          {inv.warning_count}W / {inv.duplicate_count}D
                        </span>
                      ) : (
                        <span className="text-emerald-600 font-medium">Clean</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.review_status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/invoices/${inv.id}`}
                        className="rounded-md bg-blue-50 px-3 py-1.5 font-semibold text-blue-700 hover:bg-blue-100"
                      >
                        Inspect
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
