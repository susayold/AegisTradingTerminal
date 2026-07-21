"use client";

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  Cell,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const tooltipStyle = { background: "#0c1729", border: "1px solid #253654", borderRadius: 8, color: "#e6edf7" };

export function FairCurveChart({ data }: { data: Array<Record<string, string>> }) {
  const normalized = data.map((item) => ({ ...item, market: Number(item.market), fair: Number(item.fair), low: Number(item.low), high: Number(item.high) }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={normalized} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" />
        <XAxis dataKey="tenor" stroke="#7890ad" tickLine={false} />
        <YAxis stroke="#7890ad" tickLine={false} domain={["auto", "auto"]} width={72} />
        <Tooltip contentStyle={tooltipStyle} />
        <Legend />
        <Line type="monotone" dataKey="market" name="Market" stroke="#4ea1ff" strokeWidth={2} dot={{ r: 3 }} />
        <Line type="monotone" dataKey="fair" name="Fair value" stroke="#40d39c" strokeWidth={2} dot={{ r: 3 }} />
        <Line type="monotone" dataKey="low" name="Band low" stroke="#7c8ba1" strokeDasharray="4 4" dot={false} />
        <Line type="monotone" dataKey="high" name="Band high" stroke="#7c8ba1" strokeDasharray="4 4" dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function PnlChart({ data }: { data: Array<Record<string, string>> }) {
  const normalized = data.map((item) => ({ shock: Number(item.shock_pct), gross: Number(item.gross_pnl), net: Number(item.net_pnl) }));
  return (
    <ResponsiveContainer width="100%" height={300}>
      <AreaChart data={normalized} margin={{ top: 8, right: 16, left: 16, bottom: 0 }}>
        <defs>
          <linearGradient id="netPnl" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#40d39c" stopOpacity={0.35} />
            <stop offset="95%" stopColor="#40d39c" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" />
        <XAxis dataKey="shock" stroke="#7890ad" unit="%" />
        <YAxis stroke="#7890ad" width={84} tickFormatter={(value) => compact(value)} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => compact(Number(value))} />
        <Legend />
        <Area type="monotone" dataKey="net" name="Net P&L" stroke="#40d39c" fill="url(#netPnl)" strokeWidth={2} />
        <Line type="monotone" dataKey="gross" name="Gross P&L" stroke="#4ea1ff" dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function ScenarioChart({ data }: { data: Array<any> }) {
  const normalized = data.map((item) => ({ name: item.name.replace("Combined adverse", "Combined"), pnl: Number(item.pnl_change_quote) }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={normalized} margin={{ top: 8, right: 8, left: 12, bottom: 42 }}>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" />
        <XAxis dataKey="name" stroke="#7890ad" angle={-24} textAnchor="end" interval={0} height={64} />
        <YAxis stroke="#7890ad" width={84} tickFormatter={(value) => compact(value)} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => compact(Number(value))} />
        <ReferenceLine y={0} stroke="#6f839d" />
        <Bar dataKey="pnl" name="Δ P&L" radius={[4, 4, 0, 0]}>
          {normalized.map((item) => <Cell key={item.name} fill={item.pnl < 0 ? "#ff6b7a" : "#40d39c"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function RiskTrendChart({ data }: { data: Array<Record<string, string>> }) {
  const normalized = data.map((item) => ({
    ...item,
    date: item.date.slice(5),
    var: Number(item.var_pct),
    es: Number(item.es_pct),
    stress: Number(item.worst_stress_pct),
  }));
  return (
    <ResponsiveContainer width="100%" height={290}>
      <LineChart data={normalized} margin={{ top: 8, right: 15, left: 8, bottom: 0 }}>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" />
        <XAxis dataKey="date" stroke="#7890ad" tickLine={false} interval={4} />
        <YAxis stroke="#7890ad" unit="%" width={54} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => `${Number(value).toFixed(2)}%`} />
        <Legend />
        <ReferenceLine y={3} stroke="#ff6b7a" strokeDasharray="5 4" label={{ value: "3% limit", fill: "#ff9aa5", fontSize: 9 }} />
        <Line type="monotone" dataKey="var" name="VaR" stroke="#4ea1ff" dot={false} strokeWidth={1.8} />
        <Line type="monotone" dataKey="es" name="ES" stroke="#f5bd4f" dot={false} strokeWidth={1.8} />
        <Line type="monotone" dataKey="stress" name="Worst stress" stroke="#ff6b7a" dot={false} strokeWidth={2.2} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function LimitUtilizationChart({ data }: { data: Array<{ name: string; utilization_pct: string; status: string }> }) {
  const normalized = data.map((item) => ({ ...item, utilization: Number(item.utilization_pct) }));
  return (
    <ResponsiveContainer width="100%" height={310}>
      <BarChart data={normalized} layout="vertical" margin={{ top: 5, right: 28, left: 35, bottom: 0 }}>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" horizontal={false} />
        <XAxis type="number" stroke="#7890ad" unit="%" domain={[0, (max: number) => Math.max(110, Math.ceil(max / 20) * 20)]} />
        <YAxis type="category" dataKey="name" stroke="#7890ad" width={104} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => `${Number(value).toFixed(1)}%`} />
        <ReferenceLine x={80} stroke="#f5bd4f" strokeDasharray="4 4" />
        <ReferenceLine x={100} stroke="#ff6b7a" strokeDasharray="4 4" />
        <Bar dataKey="utilization" name="Utilization" radius={[0, 4, 4, 0]}>
          {normalized.map((item) => <Cell key={item.name} fill={item.status === "FAIL" ? "#ff6b7a" : item.status === "WARN" ? "#f5bd4f" : "#40d39c"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ConcentrationChart({ data, dimension }: { data: Array<{ dimension: string; name: string; share_pct: string; status: string }>; dimension: string }) {
  const normalized = data.filter((item) => item.dimension === dimension).map((item) => ({ ...item, share: Number(item.share_pct) }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(170, normalized.length * 44)}>
      <BarChart data={normalized} layout="vertical" margin={{ top: 5, right: 22, left: 28, bottom: 0 }}>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" horizontal={false} />
        <XAxis type="number" stroke="#7890ad" unit="%" domain={[0, 100]} />
        <YAxis type="category" dataKey="name" stroke="#7890ad" width={94} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => `${Number(value).toFixed(1)}%`} />
        <Bar dataKey="share" name="Exposure share" radius={[0, 4, 4, 0]}>
          {normalized.map((item) => <Cell key={item.name} fill={item.status === "FAIL" ? "#ff6b7a" : item.status === "WARN" ? "#f5bd4f" : "#4ea1ff"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function SensitivityChart({ data }: { data: Array<{ factor: string; equity_pct: string; direction: string }> }) {
  const normalized = data.map((item) => ({ ...item, exposure: Number(item.equity_pct) * (item.direction === "LOSS" ? -1 : 1) }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={normalized} layout="vertical" margin={{ top: 5, right: 22, left: 34, bottom: 0 }}>
        <CartesianGrid stroke="#1a2942" strokeDasharray="3 3" horizontal={false} />
        <XAxis type="number" stroke="#7890ad" unit="%" />
        <YAxis type="category" dataKey="factor" stroke="#7890ad" width={112} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => `${Number(value).toFixed(3)}% equity`} />
        <ReferenceLine x={0} stroke="#7890ad" />
        <Bar dataKey="exposure" name="Equity impact" radius={[4, 4, 4, 4]}>
          {normalized.map((item) => <Cell key={item.factor} fill={item.exposure < 0 ? "#ff6b7a" : "#40d39c"} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function compact(value: number) {
  return new Intl.NumberFormat("vi-VN", { notation: "compact", maximumFractionDigits: 2 }).format(value);
}
