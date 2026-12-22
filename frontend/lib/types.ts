export type ExplanationMode = "simple" | "professional";
export type ThemeMode = "dark" | "light";

export interface UserSummary {
  id: string;
  email?: string | null;
  phone_number?: string | null;
  username?: string | null;
  full_name: string;
  role: "standard" | "analyst" | "admin";
  is_active: boolean;
  ai_consent_granted: boolean;
  auth_provider?: string;
  created_at: string;
}

export interface UserProfile {
  user_id: string;
  email?: string | null;
  phone_number?: string | null;
  username?: string | null;
  full_name: string;
  role: string;
  auth_provider?: string;
  organization?: string | null;
  job_title?: string | null;
  bio?: string | null;
  avatar_url?: string | null;
  preferred_currency: string;
  explanation_mode: ExplanationMode;
  theme_preference: ThemeMode;
  llm_provider_override?: string | null;
  external_ai_consent: boolean;
}

export interface DocumentItem {
  id: string;
  company_id?: string | null;
  original_filename: string;
  file_ext: string;
  file_size_bytes: number;
  document_category: string;
  detected_company_name?: string | null;
  detected_currency?: string | null;
  detected_period_label?: string | null;
  detected_unit_scale?: string | null;
  status: "uploaded" | "processing" | "completed" | "partial" | "failed";
  page_count: number;
  tables_detected_count: number;
  ocr_pages_count: number;
  failed_pages: Array<{ page_number: number; error: string }>;
  processing_warnings: string[];
  error_message?: string | null;
  is_demo: boolean;
  created_at: string;
  analyzed_at?: string | null;
}

export interface FinancialMetricItem {
  id: string;
  company_id: string;
  company_name: string;
  document_id: string;
  document_name?: string | null;
  statement_category: string;
  metric_key: string;
  metric_name: string;
  period_label: string;
  period_type: string;
  raw_value: number | null;
  currency: string;
  unit_scale: string;
  normalized_value: number | null;
  normalized_millions: number | null;
  source_page?: number | null;
  table_reference?: string | null;
  source_snippet?: string | null;
  extraction_confidence: number;
  data_origin: string;
  is_verified: boolean;
}

export interface FinancialRatioItem {
  id: string;
  company_id: string;
  company_name: string;
  period_label: string;
  category: string;
  ratio_key: string;
  ratio_name: string;
  value: number | null;
  unit: string;
  formula: string;
  inputs_used: Record<string, number>;
  missing_inputs: string[];
  calculation_notes?: string | null;
  simple_explanation: string;
  professional_explanation: string;
  source_references: Array<{
    metric?: string;
    period?: string;
    document_id?: string;
    document_name?: string;
    page?: number;
    table?: string;
  }>;
  status: "calculated" | "unavailable" | "partial";
}

export interface AnomalyItem {
  id: string;
  company_id: string;
  company_name: string;
  currency: string;
  title: string;
  period_label: string;
  metric_key: string;
  metric_name: string;
  actual_value: number | null;
  previous_value: number | null;
  percentage_change: number | null;
  z_score: number | null;
  detection_method: string;
  severity: "critical" | "high" | "medium" | "low";
  explanation: string;
  supporting_source: Record<string, unknown>;
  review_status: "open" | "investigated" | "dismissed";
  reviewer_notes?: string | null;
  dismiss_reason?: string | null;
  created_at: string;
}

export interface CitationItem {
  document_id: string;
  document_name: string;
  page_number: number;
  section_name: string;
  formatted: string;
  excerpt: string;
  relevance_score?: number;
}

export interface CopilotStructuredResponse {
  direct_answer: string;
  key_financial_evidence: Array<{
    origin: string;
    statement: string;
    citation: string;
  }>;
  explanation: string;
  relevant_reporting_period: string;
  source_citations: CitationItem[];
  confidence_indicator: string;
  limitations: string;
  ai_mode_used: string;
}
