// Mirrors the backend event protocol (backend/app/agent/runner.py) and result payloads.

export type Domain = "GDPR" | "CCPA" | "FDA";
export type RiskLevel = "low" | "medium" | "high" | "critical";
export type StepStatus = "running" | "done" | "waiting" | "error";
export type CitationStatus =
  | "verified"
  | "not_in_sources"
  | "nonexistent"
  | "unrecognised"
  | "external"
  | "unverified";

export interface Source {
  id: string;
  label: string;
  title: string;
  chapter: string;
  url: string;
  excerpt: string;
  matched: string[];
  kind: "statute" | "web";
  reason: "retrieved" | "expert rule" | "looked up" | "web search";
}

export interface ReasoningStep {
  fact: string;
  provision: string;
  analysis: string;
  citation?: string;
  status?: CitationStatus;
  url?: string | null;
}

export interface Analysis {
  summary: string;
  reasoning: ReasoningStep[];
  legal_basis: string[];
  risk_level: RiskLevel;
  risk_rationale: string;
  recommended_actions: string[];
  assumptions: string;
  confidence: number;
}

export interface Check {
  name: string;
  passed: boolean;
  detail: string;
}

export interface Governance {
  status: "auto_approved" | "review_required";
  reasons: string[];
}

export interface AnalysisResult {
  type: "analysis";
  domain: Domain;
  query: string;
  clarifications: string[];
  analysis: Analysis;
  governance: Governance;
  validation: { checks: Check[]; issues: string[]; grounding: number | null; attempts: number };
  sources: Source[];
  model: string | null;
  privacy?: Record<string, number>;
}

export interface ChatResult {
  type: "chat";
  message: string;
  query?: string;
}

export interface BlockedResult {
  type: "blocked";
  message: string;
  alternatives: string[];
  query?: string;
}

export interface ErrorResult {
  type: "error";
  message: string;
  detail?: string;
  query?: string;
}

export type Result = AnalysisResult | ChatResult | BlockedResult | ErrorResult;

export interface ClarificationQuestion {
  id: string;
  text: string;
}

export type StreamEvent =
  | { type: "session"; thread_id: string }
  | { type: "step"; node: string; label: string; status: StepStatus; ms?: number }
  | { type: "detail"; node: string; text: string; model?: string }
  | { type: "clarification"; thread_id: string; reason: string; questions: ClarificationQuestion[] }
  | { type: "result"; result: Result }
  | { type: "error"; message: string }
  | { type: "done" };

export interface DomainHealth {
  name: string;
  title: string;
  grounding: "statute" | "web";
  articles?: number;
  clauses?: number;
  index_ready?: boolean;
  dense_retrieval?: boolean;
  web_search?: boolean;
}

export interface Health {
  status: "ok" | "degraded";
  version: string;
  llm: { configured: boolean; providers: string[]; disabled_providers: string[]; primary_model: string | null };
  domains: Record<Domain, DomainHealth>;
  tracing: boolean;
}
