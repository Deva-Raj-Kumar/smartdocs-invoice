"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, History, Loader2 } from "lucide-react";
import { ApiError, getAuditLogs } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { AuditLogItem } from "@/types/invoice";

export default function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getAuditLogs({ limit: 100 })
      .then((resp) => setLogs(resp.items))
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load audit logs.")
      )
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Audit Trail Logs</h1>
        <p className="mt-1 text-sm text-slate-600">
          Chronological record of PDF uploads, extraction runs, field edits,
          duplicate resolutions, and human review decisions.
        </p>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white py-16 text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600" aria-hidden="true" />
          Loading audit logs...
        </div>
      ) : error ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : logs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center text-sm text-slate-500">
          <History className="mx-auto h-8 w-8 text-slate-400" aria-hidden="true" />
          <p className="mt-2 font-medium text-slate-700">No Audit Events Yet</p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600">
                <tr className="border-b border-slate-200">
                  <th className="px-4 py-3 font-semibold">Timestamp</th>
                  <th className="px-4 py-3 font-semibold">Action</th>
                  <th className="px-4 py-3 font-semibold">Invoice</th>
                  <th className="px-4 py-3 font-semibold">Actor</th>
                  <th className="px-4 py-3 font-semibold">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 whitespace-nowrap text-slate-500">
                      {formatDateTime(log.created_at)}
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-800">
                      {log.action}
                    </td>
                    <td className="px-4 py-3">
                      {log.invoice_id ? (
                        <Link
                          href={`/invoices/${log.invoice_id}`}
                          className="font-semibold text-blue-600 hover:underline"
                        >
                          #{log.invoice_id}
                        </Link>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {log.user_name || (log.user_id ? `User #${log.user_id}` : "System")}
                    </td>
                    <td className="px-4 py-3 max-w-md truncate font-mono text-[11px] text-slate-600">
                      {log.new_values ? JSON.stringify(log.new_values) : "—"}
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
