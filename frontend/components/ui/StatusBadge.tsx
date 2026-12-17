import { formatLabel } from "@/lib/utils";
import type { ConfidenceLabel } from "@/types/invoice";

interface StatusBadgeProps {
  value: string;
}

export function StatusBadge({ value }: StatusBadgeProps) {
  const styles: Record<string, string> = {
    approved: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    completed: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    passed: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    verified: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    not_duplicate: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    ready_for_review: "bg-blue-50 text-blue-700 ring-blue-200",
    corrected: "bg-blue-50 text-blue-700 ring-blue-200",
    processing: "bg-blue-50 text-blue-700 ring-blue-200",
    under_review: "bg-amber-50 text-amber-800 ring-amber-200",
    needs_review: "bg-amber-50 text-amber-800 ring-amber-200",
    pending: "bg-amber-50 text-amber-800 ring-amber-200",
    on_hold: "bg-amber-50 text-amber-800 ring-amber-200",
    warning: "bg-amber-50 text-amber-800 ring-amber-200",
    flagged: "bg-amber-50 text-amber-800 ring-amber-200",
    failed: "bg-red-50 text-red-700 ring-red-200",
    rejected: "bg-red-50 text-red-700 ring-red-200",
    critical: "bg-red-50 text-red-700 ring-red-200",
    error: "bg-red-50 text-red-700 ring-red-200",
    confirmed_duplicate: "bg-red-50 text-red-700 ring-red-200",
    unverified: "bg-slate-100 text-slate-700 ring-slate-200",
    info: "bg-slate-100 text-slate-700 ring-slate-200",
  };

  const cls = styles[value] ?? "bg-slate-100 text-slate-700 ring-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${cls}`}
    >
      {formatLabel(value)}
    </span>
  );
}

export function ConfidenceBadge({ label }: { label: ConfidenceLabel }) {
  const styles: Record<ConfidenceLabel, string> = {
    HIGH: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    MEDIUM: "bg-amber-50 text-amber-800 ring-amber-200",
    LOW: "bg-red-50 text-red-700 ring-red-200",
  };

  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-bold tracking-wide ring-1 ring-inset ${styles[label]}`}
    >
      {label}
    </span>
  );
}
