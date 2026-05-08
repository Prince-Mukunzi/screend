/** API client for the Smart Screenshots Python backend. */

import { getPreferenceValues } from "@raycast/api";
import type { Screenshot, SearchResult, HealthStatus, Stats } from "./types";

function getBaseUrl(): string {
  const prefs = getPreferenceValues<{ apiUrl?: string }>();
  return (prefs.apiUrl || "http://127.0.0.1:7899").replace(/\/$/, "");
}

async function fetchJSON<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${getBaseUrl()}${path}`;
  const response = await fetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...options?.headers },
  });

  if (!response.ok) {
    const text = await response.text().catch(() => "Unknown error");
    throw new Error(`API error ${response.status}: ${text}`);
  }

  return response.json() as Promise<T>;
}

export async function getHealth(): Promise<HealthStatus> {
  return fetchJSON<HealthStatus>("/api/health");
}

export async function getRecentScreenshots(limit = 20): Promise<Screenshot[]> {
  return fetchJSON<Screenshot[]>(`/api/screenshots/recent?limit=${limit}`);
}

export async function getScreenshot(id: number): Promise<Screenshot> {
  return fetchJSON<Screenshot>(`/api/screenshots/${id}`);
}

export async function searchScreenshots(query: string, limit = 20): Promise<SearchResult[]> {
  return fetchJSON<SearchResult[]>(
    `/api/screenshots/search?q=${encodeURIComponent(query)}&limit=${limit}`
  );
}

export async function aiSearch(query: string): Promise<SearchResult[]> {
  return fetchJSON<SearchResult[]>("/api/screenshots/ai-search", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export async function reprocessScreenshot(id: number): Promise<Screenshot> {
  return fetchJSON<Screenshot>(`/api/screenshots/${id}/reprocess`, {
    method: "POST",
  });
}

export async function getStats(): Promise<Stats> {
  return fetchJSON<Stats>("/api/stats");
}

export function getThumbnailUrl(id: number, size = 256): string {
  return `${getBaseUrl()}/api/screenshots/${id}/thumbnail?size=${size}`;
}
