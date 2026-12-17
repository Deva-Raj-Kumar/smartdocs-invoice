"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, AlertTriangle, ClipboardCheck, Loader2 } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError, getInvoices } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";
import type { InvoiceSummary } from "@/types/invoice";

export default function ReviewQueuePage() {
  const [items, setItems] = useState<InvoiceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getInvoices({ limit: 100 })
      .then((resp) => {
        const queue = resp.items.filter(
          (inv) =>
            inv.review_status !== "approved" && inv.review_status !== "rejected"
        );
        setItems(queue);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load review queue.")
      )
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Human Review Queue</h1>
        <p className="mt-1 text-sm text-slate-600">
          Invoices awaiting clerk verification, field corrections, duplicate resolution,
          or final workflow decision.
        </p>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-16 text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
          Loading review queue...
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
          <ClipboardCheck className="mx-auto h-8 w-8 text-emerald-500" aria-hidden="true" />
          <p className="mt-2 font-medium text-slate-800">Queue Clear</p>
          <p className="mt-1 text-xs">No invoices are currently pending human review.</p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr className="border-b border-slate-200">
                  <th className="px-4 py-3 font-semibold">Invoice #</th>
                  <th className="px-4 py-3 font-semibold">Vendor</th>
                  <th className="px-4 py-3 font-semibold text-right">Amount</th>
                  <th className="px-4 py-3 font-semibold">Extraction</th>
                  <th className="px-4 py-3 font-semibold">Warnings</th>
                  <th className="px-4 py-3 font-semibold">Duplicate Status</th>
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
                    <td className="px-4 py-3 text-right font-semibold tabular-nums text-slate-900">
                      {formatCurrency(inv.total_amount, inv.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.extraction_status} />
                    </td>
                    <td className="px-4 py-3">
                      {inv.warning_count > 0 ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-amber-700">
                          <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                          {inv.warning_count}
                        </span>
                      ) : (
                        <span className="text-emerald-600">0</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {inv.has_pending_duplicates ? (
                        <StatusBadge value="pending" />
                      ) : inv.duplicate_count > 0 ? (
                        <span className="text-xs text-slate-600">
                          {inv.duplicate_count} resolved
                        </span>
                      ) : (
                        <span className="text-emerald-600 font-medium">None</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={inv.review_status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/invoices/${inv.id}`}
                        className="rounded-md bg-blue-600 px-3 py-1.5 font-semibold text-white hover:bg-blue-700"
                      >
                        Review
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
