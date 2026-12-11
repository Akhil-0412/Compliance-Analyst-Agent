import type { Domain, Result } from "@/types/api";

// Recent analyses, kept only in this browser (a per-viewer convenience).
const KEY = "compliance-analyst:history:v2";
const LIMIT = 25;

export interface HistoryItem {
  id: string;
  query: string;
  domain: Domain;
  at: number;
  result: Result;
}

export function loadHistory(): HistoryItem[] {
  try {
    const raw = window.localStorage.getItem(KEY);
    const parsed = raw ? (JSON.parse(raw) as HistoryItem[]) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveHistory(items: HistoryItem[]): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(items.slice(0, LIMIT)));
  } catch {
    /* storage full or unavailable — history is optional */
  }
}
