"use client";

import { ChangeEvent, FormEvent, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpen,
  BrainCircuit,
  ChevronRight,
  CircleDollarSign,
  Database,
  FileDown,
  Gauge,
  History,
  Info,
  LineChart as LineChartIcon,
  RefreshCw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Upload,
} from "lucide-react";
import { ConcentrationChart, FairCurveChart, LimitUtilizationChart, PnlChart, RiskTrendChart, ScenarioChart, SensitivityChart, compact } from "@/components/Charts";
import { StatusBadge } from "@/components/StatusBadge";
import { API_BASE, api } from "@/lib/api";
import type { DashboardData, DecisionRecord, InstrumentRow, KpiStatus, RiskCaseStatus, RiskKpi, Status } from "@/lib/types";

const spaces = ["Today", "Analyze", "Portfolio", "Data & Models", "Journal"] as const;
const analyzeTabs = ["Fair Value", "Risk Center", "Scenarios", "P&L", "Trade Setup"] as const;
type Space = (typeof spaces)[number];
type AnalyzeTab = (typeof analyzeTabs)[number];

function number(value: unknown): number {
  const result = Number(value ?? 0);
  return Number.isFinite(result) ? result : 0;
}

function formatRate(value: unknown, pair = ""): string {
  const numeric = number(value);
  const decimals = pair === "USD/VND" || pair === "USD/JPY" ? 2 : 5;
  return new Intl.NumberFormat("vi-VN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(numeric);
}

function formatMoney(value: unknown, currency = ""): string {
  return `${compact(number(value))}${currency ? ` ${currency}` : ""}`;
}

function age(timestamp: string): string {
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(timestamp).getTime()) / 60000));
  return minutes < 1 ? "vừa cập nhật" : `${minutes} phút trước`;
}

function MetricCard({ label, value, meta, tone = "neutral", icon }: { label: string; value: string; meta: string; tone?: "positive" | "warning" | "negative" | "neutral"; icon: React.ReactNode }) {
  return (
    <article className={`metric-card metric-${tone}`}>
      <div className="metric-heading"><span>{label}</span>{icon}</div>
      <strong>{value}</strong>
      <small>{meta}</small>
    </article>
  );
}

function InstrumentTable({ rows, selected, onSelect }: { rows: InstrumentRow[]; selected: string; onSelect: (pair: string) => void }) {
  const [query, setQuery] = useState("");
  const filtered = rows.filter((row) => row.pair.toLowerCase().includes(query.toLowerCase()));
  return (
    <section className="market-panel">
      <div className="panel-title-row">
        <div><span className="eyebrow">MARKET TERMINAL</span><h2>FX Forward watchlist</h2></div>
        <SlidersHorizontal size={17} />
      </div>
      <label className="search-box">
        <Search size={15} />
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Tìm currency pair..." aria-label="Tìm currency pair" />
      </label>
      <div className="watchlist-head"><span>Instrument</span><span>Market / Fair</span><span>Edge</span></div>
      <div className="watchlist-body">
        {filtered.map((row) => (
          <button key={row.pair} className={`watch-row ${selected === row.pair ? "selected" : ""}`} onClick={() => onSelect(row.pair)}>
            <span className="watch-name">
              <strong>{row.pair}</strong>
              <small>{row.tenor} · {row.settlement_type}</small>
              <StatusBadge status={row.status} />
            </span>
            <span className="watch-price">
              <strong>{formatRate(row.mid, row.pair)}</strong>
              <small>FV {formatRate(row.fair_value, row.pair)}</small>
              <small>{age(row.updated_at)}</small>
            </span>
            <span className={number(row.edge_bps) >= 0 ? "positive" : "negative"}>
              <strong>{number(row.edge_bps).toFixed(1)} bps</strong>
              <small>{row.quality}</small>
            </span>
            <ChevronRight size={16} className="watch-chevron" />
          </button>
        ))}
      </div>
      <div className="market-foot">
        <span><i className="dot dot-blue" /> {filtered.length} instruments</span>
        <span>Source: synthetic learning set</span>
      </div>
    </section>
  );
}

function DecisionCommand({ data }: { data: DashboardData }) {
  const command = data.decision_command;
  const base = data.summary.contract.convention.base_currency;
  return (
    <section className={`decision-command command-${command.status.toLowerCase()}`}>
      <div className="command-status">
        <span className="eyebrow">DECISION COMMAND</span>
        <div><StatusBadge status={command.status} /><strong>{command.confidence}% confidence</strong></div>
        <small>{data.mode} · {data.active_snapshot ? `Snapshot ${data.active_snapshot.id.slice(0, 8)}` : "Sample fallback"}</small>
      </div>
      <div className="command-metric">
        <span>Max safe notional</span>
        <strong>{formatMoney(command.max_safe_notional, base)}</strong>
        <small>Binding: {command.binding_constraint.replaceAll("_", " ")}</small>
      </div>
      <div className="command-copy blocker-copy">
        <span>Top blocker</span><strong>{command.top_blocker}</strong>
      </div>
      <div className="command-copy action-copy">
        <span>Next best action</span><strong>{command.next_best_action}</strong>
      </div>
      <details className="status-conditions">
        <summary>Điều gì làm thay đổi trạng thái?</summary>
        <ul>{command.what_changes_status.map((item) => <li key={item}>{item}</li>)}</ul>
      </details>
    </section>
  );
}

function Overview({ data }: { data: DashboardData }) {
  const summary = data.summary;
  const valuation = summary.valuation;
  const market = summary.market;
  const urgentCases = data.risk_intelligence.risk_cases.filter((item) => item.status === "ACTIVE" || item.status === "WATCH").slice(0, 6);
  return (
    <div className="tab-stack">
      <section className="risk-case-tape">
        <header><span>RISK RADAR</span><strong>{data.risk_intelligence.case_summary.active} ACTIVE · {data.risk_intelligence.case_summary.watch} WATCH</strong></header>
        <div>{urgentCases.map((item) => <article key={item.id}><RiskBadge status={item.status} /><span>{item.title}</span><small>{item.observed}</small></article>)}</div>
      </section>
      <section className="two-column">
        <article className="card chart-card">
          <div className="card-header"><div><span className="eyebrow">TERM STRUCTURE</span><h3>Market vs fair-value curve</h3></div><LineChartIcon size={18} /></div>
          <FairCurveChart data={data.charts.fair_curve} />
          <p className="chart-note">Band phản ánh liquidity, basis uncertainty và cross-source dispersion; không phải xác suất bảo đảm.</p>
        </article>
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">EXECUTION ECONOMICS</span><h3>Opportunity decomposition</h3></div><CircleDollarSign size={18} /></div>
          <div className="decomposition">
            <div><span>Gross gap vs mid</span><strong>{formatRate(valuation.opportunity.gross_gap_mid, data.selected_pair)}</strong></div>
            <div><span>Half-spread cost</span><strong className="negative">−{formatRate(valuation.opportunity.spread_cost_per_base, data.selected_pair)}</strong></div>
            <div><span>Funding / slippage / fees</span><strong className="negative">−{formatRate(valuation.opportunity.non_spread_cost_per_base, data.selected_pair)}</strong></div>
            <div className="decomposition-total"><span>Executable edge</span><strong className={number(valuation.opportunity.executable_edge_per_base) > 0 ? "positive" : "negative"}>{formatRate(valuation.opportunity.executable_edge_per_base, data.selected_pair)}</strong></div>
          </div>
          <div className="info-strip"><Info size={15} /><span>Entry side: {valuation.opportunity.direction === "LONG_BASE" ? "ask" : "bid"}. Mid chỉ dùng tham chiếu.</span></div>
          <dl className="mini-grid">
            <div><dt>Spot mid</dt><dd>{formatRate(market.spot_bid, data.selected_pair)} / {formatRate(market.spot_ask, data.selected_pair)}</dd></div>
            <div><dt>Forward mid</dt><dd>{formatRate(valuation.opportunity.market_mid, data.selected_pair)}</dd></div>
            <div><dt>Breakeven</dt><dd>{formatRate(valuation.opportunity.breakeven_rate, data.selected_pair)}</dd></div>
            <div><dt>Edge / noise</dt><dd>{valuation.opportunity.edge_to_noise_ratio ? number(valuation.opportunity.edge_to_noise_ratio).toFixed(2) : "N/A"}</dd></div>
          </dl>
        </article>
      </section>
      <section className="card">
        <div className="card-header"><div><span className="eyebrow">WHY THIS STATUS</span><h3>Decision rationale</h3></div><ShieldCheck size={18} /></div>
        <div className="reason-list">
          {summary.decision.reasons.map((reason: string, index: number) => <div key={index}><span>{index + 1}</span><p>{reason}</p></div>)}
        </div>
      </section>
    </div>
  );
}

function FairValue({ data }: { data: DashboardData }) {
  const valuation = data.summary.valuation;
  const sensitivity = valuation.sensitivities;
  return (
    <div className="tab-stack">
      <section className="metric-grid compact-grid">
        <MetricCard label="Fair forward" value={formatRate(valuation.fair_forward, data.selected_pair)} meta={`Band ${formatRate(valuation.fair_value_low, data.selected_pair)} – ${formatRate(valuation.fair_value_high, data.selected_pair)}`} tone="positive" icon={<Gauge size={17} />} />
        <MetricCard label="Forward points" value={formatRate(valuation.forward_points, data.selected_pair)} meta="Fair forward − spot mid" icon={<LineChartIcon size={17} />} />
        <MetricCard label="Present value" value={formatMoney(valuation.present_value_quote, data.summary.contract.convention.quote_currency)} meta={`${valuation.settlement_type} · model ${valuation.model_version}`} icon={<CircleDollarSign size={17} />} />
      </section>
      <section className="two-column">
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">CALCULATION TRACE</span><h3>Cùng một engine với Overview</h3></div><BookOpen size={18} /></div>
          <ol className="trace-list">{valuation.calculation_trace.map((item: string) => <li key={item}>{item}</li>)}</ol>
        </article>
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">SENSITIVITIES</span><h3>Local risk measures</h3></div><Activity size={18} /></div>
          <dl className="risk-list">
            <div><dt>FX delta</dt><dd>{formatMoney(sensitivity.fx_delta_quote_per_spot_unit)}</dd></div>
            <div><dt>Base curve PV01</dt><dd>{formatMoney(sensitivity.base_curve_pv01_quote)}</dd></div>
            <div><dt>Quote curve PV01</dt><dd>{formatMoney(sensitivity.quote_curve_pv01_quote)}</dd></div>
            <div><dt>Basis PV01</dt><dd>{formatMoney(sensitivity.basis_pv01_quote)}</dd></div>
          </dl>
          <h4>Model assumptions</h4>
          <ul className="assumption-list">{valuation.assumptions.map((item: string) => <li key={item}>{item}</li>)}</ul>
        </article>
      </section>
    </div>
  );
}

function riskTone(status: KpiStatus | RiskCaseStatus): "positive" | "warning" | "negative" | "neutral" {
  if (status === "PASS" || status === "CLEAR") return "positive";
  if (status === "WARN" || status === "WATCH") return "warning";
  if (status === "FAIL" || status === "ACTIVE") return "negative";
  return "neutral";
}

function RiskBadge({ status }: { status: KpiStatus | RiskCaseStatus }) {
  const normalized = status === "CLEAR" ? "pass" : status === "WATCH" ? "warn" : status === "ACTIVE" ? "fail" : status.toLowerCase();
  return <span className={`risk-badge risk-badge-${normalized}`}>{status}</span>;
}

function formatKpi(kpi: RiskKpi): string {
  if (!kpi.available || kpi.value === null) return "Unavailable";
  const numeric = number(kpi.value);
  if (kpi.unit === "count") return new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 }).format(numeric);
  if (["%", "% equity", "% portfolio", "% capital"].includes(kpi.unit)) return `${numeric.toFixed(2)}%`;
  if (kpi.unit.includes("bps") || kpi.unit === "bp equity") return `${numeric.toFixed(2)} ${kpi.unit}`;
  if (kpi.unit === "x") return `${numeric.toFixed(2)}×`;
  if (["days", "min", "steps"].includes(kpi.unit)) return `${numeric.toFixed(1)} ${kpi.unit}`;
  if (Math.abs(numeric) >= 10000) return `${compact(numeric)} ${kpi.unit}`.trim();
  return `${new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 }).format(numeric)} ${kpi.unit}`.trim();
}

function KpiCard({ kpi }: { kpi: RiskKpi }) {
  return (
    <details className={`kpi-detail kpi-${riskTone(kpi.status)}`}>
      <summary>
        <div><span>{kpi.category_label}</span><RiskBadge status={kpi.status} /></div>
        <strong>{formatKpi(kpi)}</strong>
        <h4>{kpi.label}</h4>
        <small>Target: {kpi.target || "Chưa cấu hình"}</small>
      </summary>
      <div className="kpi-definition">
        <p>{kpi.description}</p>
        <dl>
          <div><dt>Công thức</dt><dd>{kpi.formula}</dd></div>
          <div><dt>Nguồn</dt><dd>{kpi.source}</dd></div>
          <div><dt>WARN</dt><dd>{kpi.warning_threshold || "Context-specific"}</dd></div>
          <div><dt>FAIL</dt><dd>{kpi.fail_threshold || "Context-specific"}</dd></div>
          <div><dt>Scope</dt><dd>{kpi.scope}</dd></div>
          <div><dt>Role</dt><dd>{kpi.priority}</dd></div>
        </dl>
      </div>
    </details>
  );
}

function KpiExplorer({ data, allowedCategories }: { data: DashboardData; allowedCategories?: string[] }) {
  const intelligence = data.risk_intelligence;
  const categories = intelligence.category_summary.filter((item) => !allowedCategories || allowedCategories.includes(item.id));
  const [category, setCategory] = useState("ALL");
  const [status, setStatus] = useState("ALL");
  const [query, setQuery] = useState("");
  useEffect(() => {
    if (category !== "ALL" && allowedCategories && !allowedCategories.includes(category)) setCategory("ALL");
  }, [allowedCategories, category]);
  const filtered = intelligence.kpis.filter((kpi) =>
    (!allowedCategories || allowedCategories.includes(kpi.category)) &&
    (category === "ALL" || kpi.category === category) &&
    (status === "ALL" || kpi.status === status) &&
    `${kpi.label} ${kpi.description} ${kpi.formula} ${kpi.source}`.toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <section className="card kpi-explorer">
      <div className="card-header"><div><span className="eyebrow">KPI CONTROL LIBRARY</span><h3>{filtered.length}/{intelligence.kpis.filter((kpi) => !allowedCategories || allowedCategories.includes(kpi.category)).length} KPI đang hiển thị</h3></div><Gauge size={18} /></div>
      <div className="filter-bar">
        <label><Search size={14} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Tìm KPI, công thức, nguồn..." /></label>
        <select value={category} onChange={(event) => setCategory(event.target.value)}><option value="ALL">Tất cả nhóm</option>{categories.map((item) => <option value={item.id} key={item.id}>{item.label} ({item.count})</option>)}</select>
        <select value={status} onChange={(event) => setStatus(event.target.value)}><option value="ALL">Tất cả trạng thái</option><option>FAIL</option><option>WARN</option><option>PASS</option><option>UNAVAILABLE</option></select>
      </div>
      <div className="kpi-grid">{filtered.map((kpi) => <KpiCard key={kpi.id} kpi={kpi} />)}</div>
    </section>
  );
}

function RiskCases({ data }: { data: DashboardData }) {
  const [filter, setFilter] = useState<RiskCaseStatus | "ALL">("ALL");
  const cases = data.risk_intelligence.risk_cases
    .filter((item) => filter === "ALL" || item.status === filter)
    .sort((a, b) => ({ ACTIVE: 0, WATCH: 1, UNAVAILABLE: 2, CLEAR: 3 }[a.status] - { ACTIVE: 0, WATCH: 1, UNAVAILABLE: 2, CLEAR: 3 }[b.status]));
  return (
    <section className="card">
      <div className="card-header"><div><span className="eyebrow">RISK CASE REGISTER</span><h3>Trigger → impact → action</h3></div><ShieldCheck size={18} /></div>
      <div className="case-filter">{(["ALL", "ACTIVE", "WATCH", "CLEAR", "UNAVAILABLE"] as const).map((item) => <button key={item} className={filter === item ? "active" : ""} onClick={() => setFilter(item)}>{item}{item !== "ALL" ? ` ${data.risk_intelligence.risk_cases.filter((riskCase) => riskCase.status === item).length}` : ` ${data.risk_intelligence.risk_cases.length}`}</button>)}</div>
      <div className="case-grid">{cases.map((riskCase) => <article key={riskCase.id} className={`case-card case-${riskTone(riskCase.status)}`}>
        <header><div><RiskBadge status={riskCase.status} /><span className={`severity severity-${riskCase.severity.toLowerCase()}`}>{riskCase.severity}</span></div><small>{riskCase.category} · {riskCase.horizon}</small></header>
        <h4>{riskCase.title}</h4>
        <dl><div><dt>Trigger</dt><dd>{riskCase.trigger}</dd></div><div><dt>Observed</dt><dd>{riskCase.observed}</dd></div><div><dt>Threshold</dt><dd>{riskCase.threshold}</dd></div></dl>
        <p><strong>Impact:</strong> {riskCase.impact}</p>
        <p className="case-action"><strong>Action:</strong> {riskCase.action}</p>
        <footer>Evidence: {riskCase.evidence}</footer>
      </article>)}</div>
    </section>
  );
}

function RiskCenter({ data }: { data: DashboardData }) {
  const intelligence = data.risk_intelligence;
  const hero = intelligence.kpis.filter((item) => item.priority === "HERO").slice(0, 8);
  return (
    <div className="tab-stack">
      <section className="risk-command-bar">
        <div><span>ACTIVE</span><strong className="negative">{intelligence.case_summary.active}</strong><small>{intelligence.case_summary.critical_active} critical</small></div>
        <div><span>WATCH</span><strong className="warning">{intelligence.case_summary.watch}</strong><small>cần theo dõi</small></div>
        <div><span>KPI FAIL</span><strong className="negative">{intelligence.metric_summary.fail}</strong><small>/ {intelligence.metric_summary.total} metrics</small></div>
        <div><span>KPI WARN</span><strong className="warning">{intelligence.metric_summary.warn}</strong><small>{intelligence.metric_summary.categories} categories</small></div>
        <div><span>NO DIVERSIFICATION</span><strong>0%</strong><small>correlation chưa validated</small></div>
      </section>
      <section className="hero-kpi-grid">{hero.map((kpi) => <KpiCard key={kpi.id} kpi={kpi} />)}</section>
      <section className="two-column risk-chart-grid">
        <article className="card chart-card"><div className="card-header"><div><span className="eyebrow">30-DAY RISK TREND · SIMULATION</span><h3>VaR, ES và designed stress / equity</h3></div><LineChartIcon size={18} /></div><RiskTrendChart data={intelligence.trend} /><p className="chart-note">Illustrative backcast từ snapshot synthetic hiện tại; không phải observed history.</p></article>
        <article className="card chart-card"><div className="card-header"><div><span className="eyebrow">LIMIT UTILIZATION</span><h3>Budget consumed và headroom</h3></div><Gauge size={18} /></div><LimitUtilizationChart data={intelligence.limit_utilization} /></article>
      </section>
      <RiskCases data={data} />
      <section className="category-scorecard">{intelligence.category_summary.map((item) => <article key={item.id}><header><strong>{item.label}</strong><span>{item.count} KPI</span></header><div><i className="score-pass" style={{ width: `${item.count ? item.pass / item.count * 100 : 0}%` }} /><i className="score-warn" style={{ width: `${item.count ? item.warn / item.count * 100 : 0}%` }} /><i className="score-fail" style={{ width: `${item.count ? item.fail / item.count * 100 : 0}%` }} /></div><footer><span className="positive">{item.pass} pass</span><span className="warning">{item.warn} warn</span><span className="negative">{item.fail} fail</span><span>{item.unavailable} n/a</span></footer></article>)}</section>
      <KpiExplorer data={data} />
    </div>
  );
}

function Portfolio({ data }: { data: DashboardData }) {
  const intelligence = data.risk_intelligence;
  const [dimension, setDimension] = useState("Counterparty");
  const dimensions = Array.from(new Set(intelligence.concentrations.map((item) => item.dimension)));
  return (
    <div className="tab-stack">
      <section className="two-column">
        <article className="card chart-card"><div className="card-header"><div><span className="eyebrow">CONCENTRATION</span><h3>Exposure share by {dimension}</h3></div><select value={dimension} onChange={(event) => setDimension(event.target.value)}>{dimensions.map((item) => <option key={item}>{item}</option>)}</select></div><ConcentrationChart data={intelligence.concentrations} dimension={dimension} /></article>
        <article className="card chart-card"><div className="card-header"><div><span className="eyebrow">SENSITIVITY WATERFALL</span><h3>Factor impact / equity</h3></div><Activity size={18} /></div><SensitivityChart data={intelligence.sensitivities} /></article>
      </section>
      <section className="card table-card"><div className="card-header"><div><span className="eyebrow">PORTFOLIO EXPOSURE</span><h3>Gross, delta và conservative stress</h3></div><BarChart3 size={18} /></div><div className="scroll-table"><table><thead><tr><th>Pair</th><th>Side</th><th>Tenor</th><th>Settlement</th><th>Counterparty</th><th>Market value USD</th><th>PV USD</th><th>Δ 1% USD</th><th>Stress USD</th><th>Share</th><th>Status</th></tr></thead><tbody>{intelligence.portfolio_rows.map((row) => <tr key={row.pair}><td><strong>{row.pair}</strong></td><td>{row.direction}</td><td>{row.tenor}</td><td>{row.settlement_type}</td><td>{row.counterparty}</td><td>{formatMoney(row.market_value_usd, "USD")}</td><td className={number(row.pv_usd) >= 0 ? "positive" : "negative"}>{formatMoney(row.pv_usd, "USD")}</td><td>{formatMoney(row.delta_1pct_usd, "USD")}</td><td className="negative">{formatMoney(row.stress_loss_usd, "USD")}</td><td>{number(row.stress_share_pct).toFixed(1)}%</td><td><RiskBadge status={row.status as KpiStatus} /></td></tr>)}</tbody></table></div></section>
      <section className="card"><div className="card-header"><div><span className="eyebrow">HEDGE ALTERNATIVES</span><h3>So sánh phương án, không phát lệnh</h3></div><ShieldCheck size={18} /></div><div className="alternative-grid">{data.hedge_alternatives.map((item) => <article key={item.action}><span>{item.action.replaceAll("_", " ")}</span><strong>{item.scope}</strong><p>{item.rationale}</p><small>{item.impact}</small></article>)}</div></section>
      <KpiExplorer data={data} allowedCategories={["PORTFOLIO", "LIMITS"]} />
    </div>
  );
}

function Scenarios({ data }: { data: DashboardData }) {
  const intelligence = data.risk_intelligence;
  const [templates, setTemplates] = useState<any[]>([]);
  const [studioResult, setStudioResult] = useState<any[]>([]);
  const [studioMessage, setStudioMessage] = useState("");
  useEffect(() => { api.scenarioTemplates().then(setTemplates).catch(() => setTemplates([])); }, []);
  const runTemplate = async (template: any) => {
    setStudioMessage("Đang chạy scenario...");
    try {
      const result = await api.runScenarios({
        convention: data.summary.contract.convention,
        contract: data.summary.contract,
        market: data.summary.market,
        costs: {},
        scenarios: [{ name: template.name, spot_pct: template.spot_pct, base_rate_bps: template.base_rate_bps, quote_rate_bps: template.quote_rate_bps, basis_bps: template.basis_bps, spread_multiplier: template.spread_multiplier, slippage_bps: template.slippage_bps }],
      });
      setStudioResult(result.scenarios); setStudioMessage(`Đã chạy ${template.name} trên active snapshot.`);
    } catch (error) { setStudioMessage((error as Error).message); }
  };
  const heatColor = (value: unknown) => {
    const intensity = Math.max(-100, Math.min(100, number(value)));
    return intensity >= 0 ? `rgba(255,107,122,${0.08 + intensity / 130})` : `rgba(64,211,156,${0.08 + Math.abs(intensity) / 130})`;
  };
  return (
    <div className="tab-stack">
      <section className="card"><div className="card-header"><div><span className="eyebrow">SCENARIO STUDIO</span><h3>Official templates & correlated shocks</h3></div><SlidersHorizontal size={18} /></div><div className="alternative-grid">{templates.map((item) => <button className="scenario-template" key={item.id} onClick={() => runTemplate(item)}><span>{item.id.replaceAll("_", " ")}</span><strong>{item.name}</strong><small>Spot {(number(item.spot_pct) * 100).toFixed(1)}% · Basis {item.basis_bps} bps · Spread ×{item.spread_multiplier}</small></button>)}</div>{studioMessage && <p className="context-message">{studioMessage}</p>}{studioResult.map((item) => <div className="scenario-result" key={item.name}><strong>{item.name}</strong><span>ΔP&amp;L {formatMoney(item.pnl_change_quote)}</span><span>Forward {formatRate((number(item.forward_bid) + number(item.forward_ask)) / 2, data.selected_pair)}</span></div>)}</section>
      <section className="card chart-card"><div className="card-header"><div><span className="eyebrow">STRESS P&amp;L</span><h3>Deterministic market + liquidity scenarios</h3></div><BarChart3 size={18} /></div><ScenarioChart data={intelligence.scenario_matrix} /></section>
      <section className="card"><div className="card-header"><div><span className="eyebrow">RISK-FACTOR HEATMAP</span><h3>Shock intensity và equity impact</h3></div><Activity size={18} /></div><div className="heatmap"><div className="heatmap-head"><span>Scenario</span>{["Spot", "Base curve", "Quote curve", "Basis", "Liquidity"].map((factor) => <span key={factor}>{factor}</span>)}<span>P&amp;L / equity</span></div>{intelligence.risk_factor_heatmap.map((row) => <div className="heatmap-row" key={row.scenario}><strong>{row.scenario}</strong>{row.cells.map((cell) => <span key={cell.factor} style={{ background: heatColor(cell.intensity) }}>{number(cell.intensity).toFixed(0)}</span>)}<span className={number(row.pnl_equity_pct) < 0 ? "negative" : "positive"}>{number(row.pnl_equity_pct).toFixed(2)}%</span></div>)}</div></section>
      <section className="card table-card"><div className="card-header"><div><span className="eyebrow">SCENARIO MATRIX</span><h3>Market loss tách riêng liquidity cost</h3></div></div><div className="scroll-table"><table><thead><tr><th>Scenario</th><th>Spot</th><th>Fair forward</th><th>Market ΔP&amp;L</th><th>Liquidity cost</th><th>Total ΔP&amp;L</th><th>% equity</th><th>Driver</th><th>Status</th></tr></thead><tbody>{intelligence.scenario_matrix.map((item) => <tr key={item.name}><td>{item.name}</td><td>{formatRate(item.spot, data.selected_pair)}</td><td>{formatRate(item.fair_forward, data.selected_pair)}</td><td className={number(item.market_pnl_change_quote) >= 0 ? "positive" : "negative"}>{formatMoney(item.market_pnl_change_quote)}</td><td className="negative">{formatMoney(item.liquidity_cost_quote)}</td><td className={number(item.pnl_change_quote) >= 0 ? "positive" : "negative"}>{formatMoney(item.pnl_change_quote)}</td><td>{number(item.pnl_equity_pct).toFixed(2)}%</td><td>{item.primary_driver}</td><td><RiskBadge status={item.status as KpiStatus} /></td></tr>)}</tbody></table></div></section>
      <KpiExplorer data={data} allowedCategories={["MARKET_RISK", "TAIL_RISK", "LIQUIDITY"]} />
    </div>
  );
}

function DataModel({ data }: { data: DashboardData }) {
  const entries = Object.entries(data.risk_intelligence.methodology);
  return (
    <div className="tab-stack">
      <section className="card"><div className="card-header"><div><span className="eyebrow">MEASUREMENT GOVERNANCE</span><h3>Methodology và guardrails</h3></div><Database size={18} /></div><div className="method-grid">{entries.map(([key, value]) => <article key={key}><strong>{key.replaceAll("_", " ")}</strong><p>{value}</p></article>)}</div><div className="info-strip warning-strip"><Info size={15} /><span>SIMULATION metrics không được tạo trade-ready PASS. Threshold hiện là provisional MVP operating limits và phải được phê duyệt trước khi dùng dữ liệu thật.</span></div></section>
      <KpiExplorer data={data} allowedCategories={["DATA_QUALITY", "MODEL_RISK", "SETTLEMENT", "DECISION"]} />
    </div>
  );
}

function GovernancePanel({ data }: { data: DashboardData }) {
  const [models, setModels] = useState<any[]>([]);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  useEffect(() => {
    Promise.all([api.models(), api.alerts(), api.snapshots(), api.events()])
      .then(([modelRows, alertResult, snapshotRows, eventRows]) => {
        setModels(modelRows); setAlerts(alertResult.alerts); setSnapshots(snapshotRows); setEvents(eventRows);
      })
      .catch(() => undefined);
  }, [data.active_snapshot?.id]);
  return (
    <div className="tab-stack">
      <section className="governance-grid">
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">ACTIVE DATA PRODUCT</span><h3>Snapshot & lineage</h3></div><Database size={18} /></div>
          {data.active_snapshot ? <dl className="risk-list">
            <div><dt>Status</dt><dd><RiskBadge status={data.active_snapshot.status === "ACTIVE" ? "PASS" : "WARN"} /></dd></div>
            <div><dt>Mode</dt><dd>{data.active_snapshot.mode}</dd></div>
            <div><dt>Snapshot ID</dt><dd>{data.active_snapshot.id}</dd></div>
            <div><dt>Activated</dt><dd>{new Date(data.active_snapshot.activated_at).toLocaleString("vi-VN")}</dd></div>
          </dl> : <div className="empty-state"><AlertTriangle size={20} /><p>Chưa có snapshot ACTIVE. Dashboard dùng sample SIMULATION.</p></div>}
          <small>{snapshots.length} version đã lưu · không tự động thay thế active data.</small>
        </article>
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">MODEL REGISTRY</span><h3>Approved use & validation</h3></div><BrainCircuit size={18} /></div>
          <div className="model-list">{models.map((model) => <div key={model.id}><RiskBadge status={model.status === "VALIDATED" ? "PASS" : "WARN"} /><section><strong>{model.name} · {model.version}</strong><p>{model.approved_use}</p><small>Owner {model.owner} · next validation {model.next_validation_at ? new Date(model.next_validation_at).toLocaleDateString("vi-VN") : "chưa đặt"}</small></section></div>)}</div>
        </article>
      </section>
      <section className="two-column">
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">OPERATIONAL ALERTS</span><h3>{alerts.length} việc cần chú ý</h3></div><AlertTriangle size={18} /></div>
          <div className="alert-list">{alerts.length ? alerts.map((item, index) => <div key={`${item.code}-${index}`}><span className={`severity severity-${String(item.severity).toLowerCase()}`}>{item.severity}</span><section><strong>{item.code.replaceAll("_", " ")}</strong><p>{item.message}</p></section></div>) : <p className="empty-state">Không có operational alert.</p>}</div>
        </article>
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">OFFICIAL EVENT CALENDAR</span><h3>Event risk & review window</h3></div><History size={18} /></div>
          <div className="alert-list">{events.length ? events.slice(0, 8).map((event) => <div key={event.id}><span className={`severity severity-${event.materiality.toLowerCase()}`}>{event.materiality}</span><section><strong>{event.title}</strong><p>{event.source} · {event.currencies.join("/")} · {new Date(event.starts_at).toLocaleString("vi-VN")}</p></section></div>) : <p className="empty-state">Chưa có official event được cấu hình.</p>}</div>
        </article>
      </section>
      <DataModel data={data} />
    </div>
  );
}

function Pnl({ data }: { data: DashboardData }) {
  const attribution = data.summary.valuation.pnl_attribution;
  return (
    <div className="tab-stack">
      <section className="card chart-card">
        <div className="card-header"><div><span className="eyebrow">MATURITY PAYOFF</span><h3>Gross và net P&L theo spot shock</h3></div><LineChartIcon size={18} /></div>
        <PnlChart data={data.charts.pnl_curve} />
      </section>
      <section className="metric-grid compact-grid">
        <MetricCard label="Current MTM" value={formatMoney(data.summary.valuation.present_value_quote, data.summary.contract.convention.quote_currency)} meta="Discounted to valuation date" tone={number(data.summary.valuation.present_value_quote) >= 0 ? "positive" : "negative"} icon={<CircleDollarSign size={17} />} />
        <MetricCard label="Carry component" value={formatMoney(data.summary.valuation.carry_quote)} meta="Rate differential contribution" icon={<History size={17} />} />
        <MetricCard label="Basis adjustment" value={formatMoney(data.summary.valuation.basis_adjustment_quote)} meta="Separated from raw CIP" icon={<Activity size={17} />} />
      </section>
      <section className="card table-card">
        <div className="card-header"><div><span className="eyebrow">P&amp;L ATTRIBUTION</span><h3>Spot, carry, curve, basis và costs</h3></div><BarChart3 size={18} /></div>
        <div className="attribution-grid">
          {[
            ["Spot move", attribution.spot_move_quote], ["Carry", attribution.carry_quote],
            ["Curve discount", attribution.curve_discount_quote], ["Basis", attribution.basis_quote],
            ["Spread / slippage", attribution.spread_slippage_quote], ["Fees", attribution.fees_quote],
            ["Funding", attribution.funding_quote], ["Other costs", attribution.other_costs_quote],
          ].map(([label, value]) => <div key={String(label)}><span>{label}</span><strong className={number(value) >= 0 ? "positive" : "negative"}>{formatMoney(value)}</strong></div>)}
        </div>
      </section>
    </div>
  );
}

function TradeSetup({ data }: { data: DashboardData }) {
  const [equity, setEquity] = useState(number(data.summary.contract.account_equity_quote));
  const [riskPct, setRiskPct] = useState(1);
  const [entry, setEntry] = useState(number(data.summary.valuation.opportunity.market_entry));
  const [stop, setStop] = useState(number(data.summary.valuation.opportunity.market_entry) * 0.98);
  const [target, setTarget] = useState(number(data.summary.valuation.opportunity.market_entry) * 1.04);
  const [serverSizing, setServerSizing] = useState<any>(data.decision_command.sizing);
  const distance = Math.abs(entry - stop);
  const riskBudget = equity * riskPct / 100;
  const maximumNotional = distance > 0 ? riskBudget / distance : 0;
  const rewardRisk = distance > 0 ? Math.abs(target - entry) / distance : 0;
  useEffect(() => {
    if (!equity || !entry || !stop) return;
    const worstStress = Math.max(0, ...data.risk_intelligence.scenario_matrix.map((item) => -number(item.pnl_change_quote)));
    const timer = window.setTimeout(() => {
      api.sizing({ current_notional: data.summary.contract.notional_base, account_equity_quote: equity, entry_rate: entry, stop_rate: stop, risk_budget_pct: riskPct, worst_stress_loss_quote: worstStress, max_stress_pct: 5 })
        .then(setServerSizing).catch(() => undefined);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [equity, riskPct, entry, stop, data]);
  return (
    <div className="tab-stack">
      <section className="two-column trade-grid">
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">POSITION SIZING</span><h3>Trade parameters</h3></div><SlidersHorizontal size={18} /></div>
          <div className="form-grid">
            <label>Account equity<input type="number" value={equity} onChange={(e) => setEquity(Number(e.target.value))} /></label>
            <label>Risk limit / trade (%)<input type="number" step="0.1" value={riskPct} onChange={(e) => setRiskPct(Number(e.target.value))} /></label>
            <label>Entry rate<input type="number" step="0.0001" value={entry} onChange={(e) => setEntry(Number(e.target.value))} /></label>
            <label>Stop level<input type="number" step="0.0001" value={stop} onChange={(e) => setStop(Number(e.target.value))} /></label>
            <label>Target level<input type="number" step="0.0001" value={target} onChange={(e) => setTarget(Number(e.target.value))} /></label>
          </div>
        </article>
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">PRE-TRADE CHECK</span><h3>Sizing output</h3></div><ShieldCheck size={18} /></div>
          <dl className="risk-list large-values">
            <div><dt>Risk budget</dt><dd>{formatMoney(riskBudget)}</dd></div>
            <div><dt>Maximum notional</dt><dd>{formatMoney(serverSizing?.max_safe_notional ?? maximumNotional, data.summary.contract.convention.base_currency)}</dd></div>
            <div><dt>Reward / risk</dt><dd className={rewardRisk >= 2 ? "positive" : "warning"}>{rewardRisk.toFixed(2)}×</dd></div>
            <div><dt>Worst stress direction</dt><dd>{data.reverse_stress.adverse_direction.replace("_", " ")}</dd></div>
            <div><dt>Binding constraint</dt><dd><RiskBadge status={(serverSizing?.status ?? "WARN") as KpiStatus} /> {String(serverSizing?.binding_constraint ?? "CALCULATING").replaceAll("_", " ")}</dd></div>
          </dl>
          <div className="counterfactual-list">{(serverSizing?.counterfactuals ?? []).map((item: any) => <div key={item.change}><span>{item.change}</span><strong>{formatMoney(item.max_safe_notional ?? item.notional, data.summary.contract.convention.base_currency)}</strong></div>)}</div>
          <div className="info-strip warning-strip"><Info size={15} /><span>Sizing này giảm theo transaction cost và slippage trong calculation engine; không phải order ticket.</span></div>
        </article>
      </section>
      <section className="card"><div className="card-header"><div><span className="eyebrow">LIMIT CHECKS</span><h3>Configured risk policy</h3></div></div>
        <div className="limit-grid">{Object.entries(data.summary.decision.limit_checks).map(([key, check]: any) => <div key={key}><StatusBadge status={check.passed ? "PASS" : "FAIL"} /><span>{key.replaceAll("_", " ")}</span><strong>{check.value} {check.operator} {check.limit}</strong></div>)}</div>
      </section>
    </div>
  );
}

function Context({ data }: { data: DashboardData }) {
  const [news, setNews] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const refresh = async () => {
    setLoading(true); setMessage("");
    try {
      const result = await api.refreshNews();
      const items = await api.news();
      setNews(items);
      setMessage(`Đã phát hiện ${result.discovered}, thêm ${result.inserted} records.`);
    } catch (error) { setMessage(`Nguồn context chưa sẵn sàng: ${(error as Error).message}`); }
    finally { setLoading(false); }
  };
  return (
    <div className="tab-stack">
      <section className="card">
        <div className="card-header"><div><span className="eyebrow">SOURCE PRECEDENCE</span><h3>Reference và executable evidence</h3></div><Database size={18} /></div>
        <div className="source-grid">{data.source_catalog.map((source) => <a key={source.source} href={source.url} target="_blank" rel="noreferrer"><strong>{source.source}</strong><span>{source.role}</span><small>{source.control}</small></a>)}</div>
      </section>
      <section className="card">
        <div className="card-header"><div><span className="eyebrow">NEWS EVIDENCE</span><h3>Official-first, AI optional</h3></div><button className="small-button" onClick={refresh} disabled={loading}><RefreshCw size={14} className={loading ? "spin" : ""} /> Refresh</button></div>
        {message && <p className="context-message">{message}</p>}
        <div className="timeline">{(news.length ? news : data.context_preview).slice(0, 12).map((item: any, index: number) => <div key={item.id ?? `${item.source}-${index}`}><span className="timeline-dot" /><section><small>{item.source} · {item.discovery_source ?? item.status}</small><h4>{item.title}</h4>{item.url && <a href={item.url} target="_blank" rel="noreferrer">Mở nguồn gốc</a>}</section></div>)}</div>
        <div className="info-strip"><BrainCircuit size={15} /><span>AI chỉ phân loại context có citation; không được thay đổi pricing, risk hoặc decision status.</span></div>
      </section>
    </div>
  );
}

function Journal({ data }: { data: DashboardData }) {
  const [records, setRecords] = useState<DecisionRecord[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [thesis, setThesis] = useState("Fair-value gap còn dương sau executable costs.");
  const [invalidation, setInvalidation] = useState("Data quality FAIL hoặc executable edge không còn dương.");
  const [alternative, setAlternative] = useState("Observed gap có thể đến từ basis/liquidity chưa được phản ánh đầy đủ.");
  const [expectedPath, setExpectedPath] = useState("Edge hội tụ về fair-value band trong horizon đã chọn.");
  const [owner, setOwner] = useState("LOCAL_USER");
  const [reviewDate, setReviewDate] = useState(() => new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10));
  const [message, setMessage] = useState("");
  const load = async () => {
    try {
      const [history, metrics] = await Promise.all([api.decisions(), api.decisionAnalytics()]);
      setRecords(history); setAnalytics(metrics);
    } catch { setRecords([]); setAnalytics(null); }
  };
  useEffect(() => {
    void load();
  }, []);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await api.createDecision({
        instrument: data.selected_pair,
        status: data.summary.decision.status,
        thesis,
        invalidation_condition: invalidation,
        horizon: data.summary.market.tenor,
        target_rate: data.summary.valuation.fair_forward,
        stop_rate: data.summary.valuation.opportunity.breakeven_rate,
        snapshot: { market: data.summary.market, contract: data.summary.contract, as_of: data.as_of },
        result: { valuation: data.summary.valuation, decision: data.summary.decision, quality_findings: data.summary.quality_findings },
        model_version: data.summary.valuation.model_version,
        notes: "Saved from Aegis terminal",
        decision_type: "NEW_EXPOSURE",
        confidence: data.decision_command.confidence,
        alternative_hypothesis: alternative,
        expected_path: expectedPath,
        owner,
        review_date: reviewDate,
        snapshot_id: data.active_snapshot?.id ?? null,
        policy_version: "aegis-policy-1.0",
        approval_status: data.summary.decision.risk_status === "PASS" ? "NOT_REQUIRED" : "PENDING",
        risk_acknowledged: true,
      });
      setMessage("Đã lưu decision snapshot và model version.");
      load();
    } catch (error) { setMessage((error as Error).message); }
  };
  return (
    <div className="tab-stack">
      <section className="two-column journal-grid">
        <form className="card" onSubmit={submit}>
          <div className="card-header"><div><span className="eyebrow">DECISION CASE</span><h3>Lưu thesis có thể replay</h3></div><BookOpen size={18} /></div>
          <label className="text-field">Thesis<textarea value={thesis} onChange={(e) => setThesis(e.target.value)} /></label>
          <label className="text-field">Invalidation condition<textarea value={invalidation} onChange={(e) => setInvalidation(e.target.value)} /></label>
          <label className="text-field">Alternative hypothesis<textarea value={alternative} onChange={(e) => setAlternative(e.target.value)} /></label>
          <label className="text-field">Expected path<textarea value={expectedPath} onChange={(e) => setExpectedPath(e.target.value)} /></label>
          <div className="form-grid"><label>Owner<input value={owner} onChange={(e) => setOwner(e.target.value)} /></label><label>Review date<input type="date" value={reviewDate} onChange={(e) => setReviewDate(e.target.value)} /></label></div>
          <button className="primary-button" type="submit">Lưu decision snapshot</button>
          {message && <p className="context-message">{message}</p>}
        </form>
        <article className="card">
          <div className="card-header"><div><span className="eyebrow">REPLAYABLE HISTORY</span><h3>Recent decisions</h3></div><History size={18} /></div>
          <div className="journal-list">{records.length ? records.map((record) => <div key={record.id}><StatusBadge status={record.status} /><section><strong>{record.instrument} · {record.horizon}</strong><p>{record.thesis}</p><small>{new Date(record.created_at).toLocaleString("vi-VN")}</small></section><nav className="journal-actions"><a href={`${API_BASE}/decisions/${record.id}/replay`} target="_blank" rel="noreferrer">Replay</a><a href={`${API_BASE}/reports/${record.id}.pdf`} target="_blank" rel="noreferrer">PDF</a></nav></div>) : <p className="empty-state">Chưa có decision case nào được lưu.</p>}</div>
        </article>
      </section>
      <section className="metric-grid compact-grid">
        <MetricCard label="Decision cases" value={String(analytics?.total_cases ?? 0)} meta={`${analytics?.completed_cases ?? 0} có realized outcome`} icon={<BookOpen size={17} />} />
        <MetricCard label="Fair-value band coverage" value={analytics?.fair_value_band_coverage_pct ? `${number(analytics.fair_value_band_coverage_pct).toFixed(1)}%` : "Unavailable"} meta="Outcome nằm trong stored fair-value band" tone="warning" icon={<Gauge size={17} />} />
        <MetricCard label="Average model error" value={analytics?.average_model_error_bps ? `${number(analytics.average_model_error_bps).toFixed(2)} bps` : "Unavailable"} meta="Absolute outcome versus stored fair value" icon={<Activity size={17} />} />
      </section>
    </div>
  );
}

export default function TerminalPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [selectedPair, setSelectedPair] = useState<string>("");
  const [activeSpace, setActiveSpace] = useState<Space>("Today");
  const [analyzeTab, setAnalyzeTab] = useState<AnalyzeTab>("Fair Value");
  const [explain, setExplain] = useState(false);
  const [error, setError] = useState("");
  const [uploadMessage, setUploadMessage] = useState("");
  const [pendingSnapshot, setPendingSnapshot] = useState<string | null>(null);
  const load = async (pair?: string) => {
    try { setError(""); const result = await api.dashboard(pair); setData(result); setSelectedPair(result.selected_pair); }
    catch (err) { setError(`Không kết nối được API: ${(err as Error).message}`); }
  };
  useEffect(() => { load(); }, []);
  const selectedRow = useMemo(() => data?.instruments.find((row) => row.pair === data.selected_pair), [data]);
  const selectPair = (pair: string) => { setSelectedPair(pair); load(pair); };
  const upload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]; if (!file) return;
    try {
      const result = await api.upload(file);
      setPendingSnapshot(result.snapshot?.id ?? null);
      setUploadMessage(`${result.accepted}/${result.rows} dòng hợp lệ; snapshot đang STAGED và chưa ảnh hưởng dashboard.`);
    }
    catch (err) { setUploadMessage((err as Error).message); }
    event.target.value = "";
  };
  if (error) return <main className="fatal"><ShieldCheck size={42} /><h1>Aegis API chưa sẵn sàng</h1><p>{error}</p><code>.\scripts\Start-Aegis.ps1</code><button onClick={() => load()}>Thử lại</button></main>;
  if (!data || !selectedRow) return <main className="loading"><Activity className="spin" /><span>Đang khởi tạo calculation engine...</span></main>;
  const decision = data.summary.decision;
  const valuation = data.summary.valuation;
  const quoteCurrency = data.summary.contract.convention.quote_currency;
  return (
    <main className="terminal-shell">
      <header className="topbar">
        <div className="brand"><div className="brand-mark"><ShieldCheck size={21} /></div><div><strong>AEGIS</strong><span>Fair Value & Risk Terminal</span></div></div>
        <div className="topbar-center"><span className="live-pill"><i /> LOCAL</span><span>As of {new Date(data.as_of).toLocaleString("vi-VN")}</span><span className={data.mode === "LIVE" ? "live-data-pill" : "simulation-pill"}>{data.mode} DATA</span></div>
        <div className="top-actions">
          <label className="toolbar-button"><Upload size={15} /><span>Import</span><input type="file" accept=".csv,.xlsx" onChange={upload} hidden /></label>
          <button className={`toolbar-button ${explain ? "active" : ""}`} onClick={() => setExplain(!explain)}><BookOpen size={15} /> Explain</button>
          <button className="toolbar-button" onClick={() => window.print()}><FileDown size={15} /> PDF</button>
        </div>
      </header>
      {uploadMessage && <div className="upload-toast"><span>{uploadMessage}</span>{pendingSnapshot && <><button onClick={async () => { try { await api.approveSnapshot(pendingSnapshot); setUploadMessage("Snapshot đã APPROVED. Bấm Kích hoạt để thay dữ liệu dashboard."); } catch (err) { setUploadMessage((err as Error).message); } }}>Duyệt</button><button onClick={async () => { try { await api.activateSnapshot(pendingSnapshot); setPendingSnapshot(null); setUploadMessage("Snapshot đã ACTIVE và dashboard đã cập nhật."); await load(selectedPair); } catch (err) { setUploadMessage((err as Error).message); } }}>Kích hoạt</button></>}<button onClick={() => setUploadMessage("")}>×</button></div>}
      <div className="workspace">
        <InstrumentTable rows={data.instruments} selected={selectedPair} onSelect={selectPair} />
        <section className="analysis-panel">
          <header className="instrument-header">
            <div><span className="eyebrow">INSTRUMENT ANALYSIS</span><div className="instrument-title"><h1>{data.selected_pair}</h1><span>{selectedRow.tenor}</span><span>{selectedRow.settlement_type}</span><StatusBadge status={decision.status} /></div><p>{data.summary.contract.direction.replace("_", " ")} · Notional {formatMoney(data.summary.contract.notional_base, data.summary.contract.convention.base_currency)}</p></div>
            <div className="quote-block"><span>Market bid / ask</span><strong>{formatRate(selectedRow.bid, data.selected_pair)} <em>/</em> {formatRate(selectedRow.ask, data.selected_pair)}</strong><small>{age(selectedRow.updated_at)} · {selectedRow.source_kind}</small></div>
          </header>
          <DecisionCommand data={data} />
          <section className="decision-ribbon">
            <MetricCard label="Opportunity" value={`${number(valuation.opportunity.executable_edge_bps).toFixed(1)} bps`} meta={`${formatMoney(valuation.opportunity.executable_edge_quote, quoteCurrency)} after costs`} tone={decision.opportunity_status === "PASS" ? "positive" : decision.opportunity_status === "WARN" ? "warning" : "negative"} icon={<CircleDollarSign size={17} />} />
            <MetricCard label="Risk" value={decision.risk_status} meta={`ES ${formatMoney(data.historical_risk.expected_shortfall_quote, quoteCurrency)} · no diversification`} tone={decision.risk_status === "PASS" ? "positive" : decision.risk_status === "WARN" ? "warning" : "negative"} icon={<ShieldCheck size={17} />} />
            <MetricCard label="Evidence quality" value={decision.evidence_status} meta={`${data.summary.quality_findings.length} findings · model ${valuation.model_version}`} tone={decision.evidence_status === "PASS" ? "positive" : decision.evidence_status === "WARN" ? "warning" : "negative"} icon={<Database size={17} />} />
          </section>
          <nav className="tabs primary-spaces" aria-label="Không gian nghiệp vụ">{spaces.map((space) => <button key={space} className={activeSpace === space ? "active" : ""} onClick={() => setActiveSpace(space)}>{space}</button>)}</nav>
          {activeSpace === "Analyze" && <nav className="tabs secondary-tabs" aria-label="Phân tích chi tiết">{analyzeTabs.map((tab) => <button key={tab} className={analyzeTab === tab ? "active" : ""} onClick={() => setAnalyzeTab(tab)}>{tab}</button>)}</nav>}
          <div className="tab-content">
            {activeSpace === "Today" && <Overview data={data} />}
            {activeSpace === "Analyze" && analyzeTab === "Fair Value" && <FairValue data={data} />}
            {activeSpace === "Analyze" && analyzeTab === "Risk Center" && <RiskCenter data={data} />}
            {activeSpace === "Analyze" && analyzeTab === "Scenarios" && <Scenarios data={data} />}
            {activeSpace === "Analyze" && analyzeTab === "P&L" && <Pnl data={data} />}
            {activeSpace === "Analyze" && analyzeTab === "Trade Setup" && <TradeSetup data={data} />}
            {activeSpace === "Portfolio" && <Portfolio data={data} />}
            {activeSpace === "Data & Models" && <><GovernancePanel data={data} /><Context data={data} /></>}
            {activeSpace === "Journal" && <Journal data={data} />}
          </div>
          {explain && <aside className="explain-drawer"><div className="card-header"><div><span className="eyebrow">EXPLAIN MODE</span><h3>Calculation lineage</h3></div><button onClick={() => setExplain(false)}>×</button></div><ol className="trace-list">{valuation.calculation_trace.map((item: string) => <li key={item}>{item}</li>)}</ol><p><strong>Source:</strong> {data.summary.market.source_name}</p><p><strong>Observed:</strong> {new Date(data.summary.market.observed_at).toLocaleString("vi-VN")}</p><p><strong>Model:</strong> {valuation.model_version}</p></aside>}
        </section>
      </div>
      <footer className="footerbar"><span>{data.disclaimer}</span><span>Pricing source must be user/broker verified for trade-ready PASS.</span></footer>
    </main>
  );
}
