export type ExtractionStatus = "pending" | "processing" | "completed" | "failed";

export type ReviewStatus =
  | "pending"
  | "ready_for_review"
  | "under_review"
  | "approved"
  | "rejected"
  | "on_hold";

export type ReviewDecision =
  | "approved"
  | "rejected"
  | "on_hold"
  | "correction_requested";

export type ConfidenceLabel = "HIGH" | "MEDIUM" | "LOW";

export interface VendorItem {
  id: number;
  vendor_name: string;
  normalized_name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  tax_registration_number: string | null;
  bank_account_last4: string | null;
  is_active: boolean;
  invoice_count: number;
  created_at: string | null;
}

export interface VendorListResponse {
  total: number;
  limit: number;
  offset: number;
  items: VendorItem[];
}

export interface InvoiceDocumentItem {
  id: number;
  invoice_id: number;
  original_filename: string;
  stored_filename: string;
  mime_type: string;
  file_size: number;
  sha256_hash: string;
  page_count: number | null;
  document_status: string;
  uploaded_at: string | null;
}

export interface InvoiceLineItem {
  id: number;
  line_number: number;
  item_description: string;
  quantity: string;
  unit_price: string | null;
  tax_rate: string | null;
  tax_amount: string | null;
  discount_amount: string | null;
  line_total: string;
}

export interface InvoiceTaxItem {
  id: number;
  tax_name: string;
  tax_rate: string | null;
  taxable_amount: string | null;
  tax_amount: string;
}

export interface ExtractedFieldItem {
  id: number;
  field_name: string;
  extracted_value: string | null;
  normalized_value: string | null;
  confidence_score: string | null;
  confidence_label: ConfidenceLabel;
  source_page: number | null;
  source_text: string | null;
  verification_status: string;
  corrected_value: string | null;
  verified_by: number | null;
  verified_at: string | null;
}

export interface ExtractionRunItem {
  id: number;
  invoice_id: number;
  document_id: number;
  provider: string | null;
  model_name: string | null;
  extraction_method: string;
  processing_status: string;
  error_message: string | null;
  processing_time_ms: number | null;
  started_at: string | null;
  completed_at: string | null;
  raw_ai_response: Record<string, unknown> | null;
  fields: ExtractedFieldItem[];
}

export interface ValidationResultItem {
  id: number;
  rule_code: string;
  rule_name: string;
  severity: "info" | "warning" | "error" | "critical";
  validation_status: "passed" | "failed" | "needs_review";
  message: string;
  expected_value: string | null;
  actual_value: string | null;
  created_at: string | null;
}

export interface DuplicateMatchItem {
  id: number;
  invoice_id: number;
  matched_invoice_id: number;
  matched_invoice_number: string | null;
  matched_vendor_name: string | null;
  matched_total_amount: string | null;
  matched_invoice_date: string | null;
  match_type: string;
  similarity_score: string | null;
  review_status: "pending" | "confirmed_duplicate" | "not_duplicate";
  reviewed_by: number | null;
  reviewed_at: string | null;
  created_at: string | null;
}

export interface InvoiceReviewEntry {
  id: number;
  invoice_id: number;
  reviewer_id: number;
  reviewer_name: string | null;
  decision: ReviewDecision;
  comments: string | null;
  reviewed_at: string | null;
}

export interface InvoiceSummary {
  id: number;
  vendor_id: number | null;
  vendor_name: string | null;
  extracted_vendor_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string;
  subtotal: string | null;
  tax_amount: string | null;
  discount_amount: string | null;
  other_charges: string | null;
  total_amount: string | null;
  extraction_status: ExtractionStatus;
  review_status: ReviewStatus;
  warning_count: number;
  critical_error_count: number;
  duplicate_count: number;
  has_pending_duplicates: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface InvoiceDetail extends InvoiceSummary {
  vendor: VendorItem | null;
  documents: InvoiceDocumentItem[];
  line_items: InvoiceLineItem[];
  taxes: InvoiceTaxItem[];
  extracted_fields: ExtractedFieldItem[];
  latest_extraction_run: ExtractionRunItem | null;
  validation_results: ValidationResultItem[];
  duplicate_matches: DuplicateMatchItem[];
  reviews: InvoiceReviewEntry[];
  workflow_notice: string;
}

export interface InvoiceListResponse {
  total: number;
  limit: number;
  offset: number;
  items: InvoiceSummary[];
}

export interface StatusCountItem {
  status: string;
  count: number;
}

export interface DashboardStats {
  total_invoices: number;
  extracted_successfully: number;
  pending_reviews: number;
  duplicate_warnings: number;
  failed_extractions: number;
  status_distribution: StatusCountItem[];
  recent_invoices: InvoiceSummary[];
}

export interface AuditLogItem {
  id: number;
  invoice_id: number | null;
  user_id: number | null;
  user_name: string | null;
  action: string;
  entity_type: string | null;
  entity_id: number | null;
  old_values: Record<string, unknown> | null;
  new_values: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string | null;
}

export interface AuditLogListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AuditLogItem[];
}
