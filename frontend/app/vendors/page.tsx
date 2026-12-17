"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Building2, Loader2 } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError, getVendors } from "@/lib/api";
import type { VendorItem } from "@/types/invoice";

export default function VendorsPage() {
  const [vendors, setVendors] = useState<VendorItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getVendors()
      .then((resp) => setVendors(resp.items))
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load vendors.")
      )
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Verified Vendors</h1>
        <p className="mt-1 text-sm text-slate-600">
          Supplier directory used for vendor identity verification and duplicate
          invoice matching.
        </p>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-16 text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
          Loading suppliers...
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : vendors.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-500">
          <Building2 className="mx-auto h-8 w-8 text-slate-400" aria-hidden="true" />
          <p className="mt-2 font-medium text-slate-700">No Verified Vendors Yet</p>
          <p className="mt-1 text-xs">
            Vendors are registered automatically once a reviewer approves an extracted
            supplier invoice.
          </p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600">
              <tr className="border-b border-slate-200">
                <th className="px-4 py-3 font-semibold">Vendor Name</th>
                <th className="px-4 py-3 font-semibold">Normalized Key</th>
                <th className="px-4 py-3 font-semibold">Tax ID</th>
                <th className="px-4 py-3 font-semibold">Contact</th>
                <th className="px-4 py-3 font-semibold text-right">Invoices</th>
                <th className="px-4 py-3 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {vendors.map((v) => (
                <tr key={v.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-semibold text-slate-900">
                    {v.vendor_name}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-500">
                    {v.normalized_name}
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    {v.tax_registration_number || "—"}
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {v.email || v.phone || "—"}
                  </td>
                  <td className="px-4 py-3 text-right font-bold tabular-nums text-slate-900">
                    {v.invoice_count}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge value={v.is_active ? "verified" : "on_hold"} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
