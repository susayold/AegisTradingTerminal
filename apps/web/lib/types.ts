export type Status = "PASS" | "WARN" | "FAIL";
export type KpiStatus = Status | "UNAVAILABLE";
export type RiskCaseStatus = "ACTIVE" | "WATCH" | "CLEAR" | "UNAVAILABLE";

export interface RiskKpi {
  id: string;
  label: string;
  category: string;
  category_label: string;
  value: string | number | null;
  unit: string;
  status: KpiStatus;
  available: boolean;
  formula: string;
  description: string;
  source: string;
  target: string;
  warning_threshold: string;
  fail_threshold: string;
  priority: "HERO" | "DIAGNOSTIC" | "GUARDRAIL" | "DETAIL";
  polarity: string;
  trend_delta: string | null;
  scope: string;
}

export interface RiskCase {
  id: string;
  title: string;
  category: string;
  status: RiskCaseStatus;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  trigger: string;
  observed: string;
  threshold: string;
  impact: string;
  action: string;
  evidence: string;
  horizon: string;
}

export interface RiskIntelligence {
  as_of: string;
  mode: "SIMULATION" | "LIVE";
  metric_summary: { total: number; pass: number; warn: number; fail: number; unavailable: number; categories: number };
  category_summary: Array<{ id: string; label: string; count: number; pass: number; warn: number; fail: number; unavailable: number }>;
  kpis: RiskKpi[];
  case_summary: { active: number; watch: number; clear: number; unavailable: number; critical_active: number };
  risk_cases: RiskCase[];
  trend: Array<Record<string, string>>;
  limit_utilization: Array<{ name: string; utilization_pct: string; headroom_pct: string; status: Status; definition: string }>;
  concentrations: Array<{ dimension: string; name: string; exposure_usd: string; share_pct: string; status: Status }>;
  sensitivities: Array<{ factor: string; loss_quote: string; equity_pct: string; direction: string }>;
  scenario_matrix: Array<Record<string, any>>;
  risk_factor_heatmap: Array<{ scenario: string; cells: Array<{ factor: string; intensity: string }>; pnl_equity_pct: string }>;
  portfolio_rows: Array<Record<string, any>>;
  methodology: Record<string, string>;
}

export interface InstrumentRow {
  pair: string;
  tenor: string;
  settlement_type: string;
  bid: string;
  ask: string;
  mid: string;
  fair_value: string;
  edge_bps: string;
  position: string;
  pnl: string;
  status: Status;
  quality: Status;
  updated_at: string;
  source_kind: string;
}

export interface DashboardData {
  as_of: string;
  mode: "SIMULATION" | "LIVE";
  disclaimer: string;
  selected_pair: string;
  instruments: InstrumentRow[];
  summary: any;
  charts: {
    fair_curve: Array<{ tenor: string; market: string; fair: string; low: string; high: string }>;
    pnl_curve: Array<{ spot: string; gross_pnl: string; net_pnl: string; shock_pct: string }>;
    scenarios: Array<any>;
  };
  historical_risk: any;
  reverse_stress: any;
  portfolio: any;
  hedge_alternatives: Array<{ action: string; scope: string; rationale: string; impact: string }>;
  risk_intelligence: RiskIntelligence;
  source_catalog: Array<{ source: string; role: string; control: string; url: string }>;
  context_preview: Array<{ source: string; title: string; status: string }>;
  active_snapshot: null | {
    id: string;
    name: string;
    status: string;
    mode: "SIMULATION" | "LIVE";
    activated_at: string;
    quality_summary: Record<string, number | string[]>;
  };
  decision_command: {
    status: Status;
    confidence: number;
    max_safe_notional: string;
    sizing_status: Status;
    binding_constraint: string;
    top_blocker: string;
    next_best_action: string;
    what_changes_status: string[];
    sizing: Record<string, any>;
  };
}

export interface DecisionRecord {
  id: string;
  instrument: string;
  status: Status;
  thesis: string;
  invalidation_condition: string;
  horizon: string;
  created_at: string;
  confidence: number;
  owner: string;
  review_date: string | null;
  decision_type: string;
}
