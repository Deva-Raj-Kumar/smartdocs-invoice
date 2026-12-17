import type {
  AuditLogListResponse,
  DashboardStats,
  InvoiceDetail,
  InvoiceListResponse,
  ReviewDecision,
  VendorListResponse,
} from "@/types/invoice";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status = 500) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Unable to reach the Smart Invoice backend API.", 0);
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const detail =
      typeof data === "object" &&
      data !== null &&
      "detail" in data &&
      typeof (data as { detail: unknown }).detail === "string"
        ? (data as { detail: string }).detail
        : `Request failed with status ${response.status}`;
    throw new ApiError(detail, response.status);
  }

  return data as T;
}

export function uploadInvoicePdf(
  file: File,
  onProgress?: (percent: number) => void
): Promise<InvoiceDetail> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/invoices/upload`);

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = null;
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as InvoiceDetail);
        return;
      }

      const detail =
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof (body as { detail: unknown }).detail === "string"
          ? (body as { detail: string }).detail
          : `Upload failed with status ${xhr.status}`;
      reject(new ApiError(detail, xhr.status));
    };

    xhr.onerror = () => {
      reject(new ApiError("Network error while uploading PDF invoice.", 0));
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

export async function getDashboardStats(): Promise<DashboardStats> {
  return fetchJson<DashboardStats>("/dashboard/stats");
}

export async function getInvoices(params?: {
  limit?: number;
  offset?: number;
  review_status?: string;
  extraction_status?: string;
  search?: string;
}): Promise<InvoiceListResponse> {
  const query = new URLSearchParams();
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.offset) query.set("offset", String(params.offset));
  if (params?.review_status) query.set("review_status", params.review_status);
  if (params?.extraction_status) query.set("extraction_status", params.extraction_status);
  if (params?.search) query.set("search", params.search);
  const qs = query.toString();
  return fetchJson<InvoiceListResponse>(`/invoices${qs ? `?${qs}` : ""}`);
}

export async function getInvoiceDetail(invoiceId: number): Promise<InvoiceDetail> {
  return fetchJson<InvoiceDetail>(`/invoices/${invoiceId}`);
}

export function getInvoicePagePreviewUrl(invoiceId: number, page: number): string {
  return `${API_BASE_URL}/invoices/${invoiceId}/documents/preview?page=${page}`;
}

export function getInvoicePdfFileUrl(invoiceId: number): string {
  return `${API_BASE_URL}/invoices/${invoiceId}/documents/file`;
}

export async function patchInvoiceFields(
  invoiceId: number,
  corrections: Array<{
    field_name: string;
    corrected_value: string | null;
    verify: boolean;
  }>
): Promise<InvoiceDetail> {
  return fetchJson<InvoiceDetail>(`/invoices/${invoiceId}/fields`, {
    method: "PATCH",
    body: JSON.stringify({ corrections }),
  });
}

export async function submitReviewDecision(
  invoiceId: number,
  payload: { decision: ReviewDecision; comments?: string }
): Promise<{ review_status: string; workflow_notice: string }> {
  return fetchJson(`/invoices/${invoiceId}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function resolveDuplicate(
  duplicateId: number,
  payload: {
    resolution: "confirmed_duplicate" | "not_duplicate";
    comments?: string;
  }
): Promise<{ review_status: string; invoice_review_status: string }> {
  return fetchJson(`/duplicates/${duplicateId}/resolve`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getVendors(limit = 50, offset = 0): Promise<VendorListResponse> {
  return fetchJson<VendorListResponse>(`/vendors?limit=${limit}&offset=${offset}`);
}

export async function getAuditLogs(params?: {
  invoice_id?: number;
  limit?: number;
  offset?: number;
}): Promise<AuditLogListResponse> {
  const query = new URLSearchParams();
  if (params?.invoice_id) query.set("invoice_id", String(params.invoice_id));
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.offset) query.set("offset", String(params.offset));
  const qs = query.toString();
  return fetchJson<AuditLogListResponse>(`/audit-logs${qs ? `?${qs}` : ""}`);
}
