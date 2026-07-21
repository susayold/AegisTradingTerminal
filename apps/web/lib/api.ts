import type { DashboardData, DecisionRecord } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8010/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`${response.status}: ${detail}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  dashboard: (pair?: string) => request<DashboardData>(`/dashboard${pair ? `?pair=${encodeURIComponent(pair)}` : ""}`),
  decisions: () => request<DecisionRecord[]>("/decisions"),
  decisionAnalytics: () => request<any>("/decisions/analytics"),
  createDecision: (payload: unknown) => request<DecisionRecord>("/decisions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  refreshNews: () => request<{ discovered: number; inserted: number }>("/context/news/refresh", { method: "POST" }),
  news: () => request<any[]>("/context/news"),
  upload: async (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<any>("/market-data/imports", { method: "POST", body });
  },
  approveSnapshot: (id: string) => request<any>(`/market-data/snapshots/${id}/approve`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ actor: "LOCAL_DATA_OWNER" }) }),
  activateSnapshot: (id: string) => request<any>(`/market-data/snapshots/${id}/activate`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ actor: "LOCAL_RISK_OWNER" }) }),
  snapshots: () => request<any[]>("/market-data/snapshots"),
  alerts: () => request<{ count: number; alerts: any[] }>("/alerts"),
  models: () => request<any[]>("/models"),
  events: () => request<any[]>("/context/events"),
  sizing: (payload: unknown) => request<any>("/decision-support/sizing", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  scenarioTemplates: () => request<any[]>("/risk/scenario-templates"),
  runScenarios: (payload: unknown) => request<{ scenarios: any[] }>("/risk/scenarios", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
};
