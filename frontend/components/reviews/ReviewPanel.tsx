"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { AlertCircle, CheckCircle2, Loader2, ShieldAlert } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError, submitReviewDecision } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";
import type { InvoiceReviewEntry, ReviewDecision } from "@/types/invoice";

interface ReviewPanelProps {
  invoiceId: number;
  currentReviewStatus: string;
  reviews: InvoiceReviewEntry[];
  onUpdated: () => Promise<void>;
}

interface ReviewFormValues {
  decision: ReviewDecision;
  comments: string;
}

export function ReviewPanel({
  invoiceId,
  currentReviewStatus,
  reviews,
  onUpdated,
}: ReviewPanelProps) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const { register, handleSubmit, reset } = useForm<ReviewFormValues>({
    defaultValues: {
      decision: "approved",
      comments: "",
    },
  });

  const onSubmit = async (values: ReviewFormValues) => {
    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const resp = await submitReviewDecision(invoiceId, {
        decision: values.decision,
        comments: values.comments.trim() || undefined,
      });
      setSuccessMsg(resp.workflow_notice);
      reset({ decision: values.decision, comments: "" });
      await onUpdated();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to record review decision."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section
      aria-label="Human review decision workflow"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900">
          Human Review & Decision
        </h2>
        <StatusBadge value={currentReviewStatus} />
      </div>

      {/* Explicit non-payment workflow warning */}
      <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
        <span>
          <strong>Workflow Control:</strong> Human approval here marks extracted invoice
          data as verified for accounts workflow purposes only. It is{" "}
          <strong>not payment authorization</strong>.
        </span>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
        <div>
          <label
            htmlFor="review-decision"
            className="block text-xs font-semibold text-slate-700"
          >
            Reviewer Decision
          </label>
          <select
            id="review-decision"
            {...register("decision")}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-100"
          >
            <option value="approved">Approve (Workflow Verified)</option>
            <option value="on_hold">Put On Hold</option>
            <option value="correction_requested">Request Correction</option>
            <option value="rejected">Reject Invoice</option>
          </select>
        </div>

        <div>
          <label
            htmlFor="review-comments"
            className="block text-xs font-semibold text-slate-700"
          >
            Reviewer Comments
          </label>
          <textarea
            id="review-comments"
            rows={2}
            {...register("comments")}
            placeholder="Document verification checks, duplicate assessment, or rejection reason..."
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-800"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div
            role="status"
            className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
            <span>{successMsg}</span>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {submitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Recording Decision...
            </>
          ) : (
            "Submit Human Decision"
          )}
        </button>
      </form>

      {reviews.length > 0 && (
        <div className="border-t border-slate-100 pt-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Decision History
          </h3>
          <div className="mt-2 space-y-2">
            {reviews.map((rev) => (
              <div
                key={rev.id}
                className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs"
              >
                <div className="flex items-center justify-between">
                  <StatusBadge value={rev.decision} />
                  <span className="text-slate-500">{formatDateTime(rev.reviewed_at)}</span>
                </div>
                <p className="mt-1 text-slate-700">
                  Reviewer: {rev.reviewer_name || `User #${rev.reviewer_id}`}
                </p>
                {rev.comments && (
                  <p className="mt-0.5 text-slate-600">{rev.comments}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
