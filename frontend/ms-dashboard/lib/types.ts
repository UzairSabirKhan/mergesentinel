export type Band = "low" | "medium" | "high" | "critical";
export type Quality = "low" | "medium" | "high";
export type Status = "pending" | "analyzed" | "failed";

export interface Repository {
  id: string;
  full_name: string;
  default_branch: string;
  model_type: string;
  analyzed_pull_requests: number;
  average_risk: number | null;
}

export interface PullItem {
  id: string;
  number: number;
  title: string;
  author: string;
  head_ref: string;
  base_ref: string;
  additions: number;
  deletions: number;
  state: string;
  updated_at: string;
  risk_probability: number | null;
  risk_band: Band | null;
  violations: number;
  quality_category: Quality | null;
  status: Status;
}

export interface PullPage {
  items: PullItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface Violation {
  rule_id: string;
  source: string;
  target: string;
  line: number | null;
  severity: string;
  message: string;
  suggested_fix: string;
}

export interface ReportBody {
  base: string;
  head: string;
  risk?: {
    probability: number;
    band: Band;
    model_kind: string;
    retraining_needed: boolean;
    contributions: { feature: string; value: number; contribution: number }[];
  };
  change_impact?: { score: number; direct: number; indirect: number; modules: number };
  violations: Violation[];
  cdi?: { value: number; mode: string; provisional: boolean; components: Record<string, number> } | null;
  cdi_unavailable?: string | null;
  quality_category?: Quality;
  config_issues?: string[];
  policy_files_changed?: boolean;
  changed_policy_issues?: string[];
  custom_rules?: { path: string; rule_id: string | null; status: string; error: string | null }[];
}

export interface PullDetail {
  repository: { id: string; full_name: string };
  pull_request: PullItem & { head_sha: string };
  status: Status;
  failure_reason: string | null;
  analyzed_at: string | null;
  report: ReportBody | null;
}

export interface SearchResult {
  repositories: { id: string; full_name: string }[];
  pull_requests: { id: string; number: number; title: string; repository: string }[];
}

export interface ValidationIssue {
  code: string;
  kind: "syntax" | "semantic" | "warning" | "configuration";
  line: number;
  message: string;
  file: string;
}

export interface ValidationResult {
  passed: boolean;
  issues: ValidationIssue[];
  summary: Record<ValidationIssue["kind"], number>;
}
