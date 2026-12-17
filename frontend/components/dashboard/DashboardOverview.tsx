"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  CopyCheck,
  FileSpreadsheet,
  FileUp,
  Loader2,
  XCircle,
} from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError, getDashboardStats } from "@/lib/api";
import { formatCurrency, formatDateTime, formatLabel } from "@/lib/utils";
import type { DashboardStats } from "@/types/invoice";

export function DashboardOverview() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    getDashboardStats()
      .then((data) => {
        if (active) setStats(data);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load dashboard.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-20 text-sm text-slate-500">
        <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
        Loading invoice verification metrics...
      </div>
    );
  }

  if (error || !stats) {
    return (
      <div
        role="alert"
        className="flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 p-5 text-sm font-medium text-red-800"
      >
        <AlertCircle className="h-5 w-5 shrink-0 text-red-600" aria-hidden="true" />
        <span>{error ?? "Unable to load dashboard stats."}</span>
      </div>
    );
  }

  const metrics = [
    {
      label: "Total Invoices",
      value: stats.total_invoices,
      icon: FileSpreadsheet,
      tone: "text-blue-600 bg-blue-50",
    },
    {
      label: "Extracted Successfully",
      value: stats.extracted_successfully,
      icon: CheckCircle2,
      tone: "text-emerald-600 bg-emerald-50",
    },
    {
      label: "Pending Reviews",
      value: stats.pending_reviews,
      icon: Clock,
      tone: "text-amber-600 bg-amber-50",
    },
    {
      label: "Duplicate Warnings",
      value: stats.duplicate_warnings,
      icon: CopyCheck,
      tone: "text-amber-700 bg-amber-50",
    },
    {
      label: "Failed Extractions",
      value: stats.failed_extractions,
      icon: XCircle,
      tone: "text-red-600 bg-red-50",
    },
  ];

  const maxStatusCount = Math.max(
    1,
    ...stats.status_distribution.map((item) => item.count)
  );

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Invoice Verification Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Monitor AI extraction pipelines, deterministic validations, duplicate risks,
            and human review decisions.
          </p>
        </div>

        <Link
          href="/invoices/upload"
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700"
        >
          <FileUp className="h-4 w-4" aria-hidden="true" />
          Upload Invoice PDF
        </Link>
      </div>

      {/* KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {metrics.map(({ label, value, icon: Icon, tone }) => (
          <div
            key={label}
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">{label}</span>
              <span className={`rounded-lg p-2 ${tone}`}>
                <Icon className="h-4 w-4" aria-hidden="true" />
              </span>
            </div>
            <p className="mt-3 text-2xl font-bold tabular-nums text-slate-900">
              {value}
            </p>
          </div>
        ))}
      </div>

      {/* Status Distribution + Recent Invoices */}
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-bold text-slate-900">
            Review Status Distribution
          </h2>
          {stats.status_distribution.length === 0 ? (
            <p className="mt-6 text-sm text-slate-500">No invoices uploaded yet.</p>
          ) : (
            <div className="mt-4 space-y-3">
              {stats.status_distribution.map((item) => {
                const pct = Math.round((item.count / maxStatusCount) * 100);
                return (
                  <div key={item.status} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">
                        {formatLabel(item.status)}
                      </span>
                      <span className="font-bold tabular-nums text-slate-900">
                        {item.count}
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-blue-600"
                        style={{ width: `${Math.max(pct, 6)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Recent Invoices</h2>
            <Link
              href="/invoices"
              className="text-xs font-semibold text-blue-600 hover:underline"
            >
              View all
            </Link>
          </div>

          {stats.recent_invoices.length === 0 ? (
            <div className="mt-6 rounded-lg border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500">
              No invoices yet. Upload a PDF invoice to begin extraction and verification.
            </div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="pb-2.5 font-semibold">Invoice #</th>
                    <th className="pb-2.5 font-semibold">Vendor</th>
                    <th className="pb-2.5 font-semibold">Total</th>
                    <th className="pb-2.5 font-semibold">Warnings</th>
                    <th className="pb-2.5 font-semibold">Review Status</th>
                    <th className="pb-2.5 font-semibold">Uploaded</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {stats.recent_invoices.map((inv) => (
                    <tr key={inv.id} className="hover:bg-slate-50">
                      <td className="py-3 font-semibold text-blue-600">
                        <Link href={`/invoices/${inv.id}`} className="hover:underline">
                          {inv.invoice_number || `INV-#${inv.id}`}
                        </Link>
                      </td>
                      <td className="py-3 text-slate-700">
                        {inv.vendor_name || inv.extracted_vendor_name || "Unknown"}
                      </td>
                      <td className="py-3 font-medium tabular-nums text-slate-900">
                        {formatCurrency(inv.total_amount, inv.currency)}
                      </td>
                      <td className="py-3">
                        {inv.warning_count > 0 || inv.has_pending_duplicates ? (
                          <span className="inline-flex items-center gap-1 font-semibold text-amber-700">
                            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                            {inv.warning_count + inv.duplicate_count}
                          </span>
                        ) : (
                          <span className="text-emerald-600 font-medium">0</span>
                        )}
                      </td>
                      <td className="py-3">
                        <StatusBadge value={inv.review_status} />
                      </td>
                      <td className="py-3 text-slate-500">
                        {formatDateTime(inv.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
