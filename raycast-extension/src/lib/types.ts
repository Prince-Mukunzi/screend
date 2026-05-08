/** Shared TypeScript types for the Smart Screenshots Raycast extension. */

export interface Screenshot {
  id: number;
  original_name: string;
  renamed_name: string;
  original_path: string;
  current_path: string;
  category: string;
  summary: string | null;
  app: string | null;
  project: string | null;
  ocr_text: string | null;
  ocr_confidence: number | null;
  file_size: number | null;
  tags: string[];
  processed_at: string | null;
  created_at: string;
}

export interface SearchResult extends Screenshot {
  score: number;
  match_source: string;
}

export interface HealthStatus {
  status: string;
  db_count: number;
  ollama_ok: boolean;
  model: string;
}

export interface Stats {
  total: number;
  by_category: Record<string, number>;
  by_app: Record<string, number>;
}

export const CATEGORY_ICONS: Record<string, string> = {
  design: "🎨",
  code: "💻",
  terminal: "⬛",
  ai: "🤖",
  meetings: "📹",
  docs: "📄",
  inspiration: "💡",
  uncategorized: "📁",
  archive: "🗄️",
};

export function formatTimeAgo(dateStr: string): string {
  const date = new Date(dateStr);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMins < 1) return "just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;
  return date.toLocaleDateString();
}

export function formatFileSize(bytes: number | null): string {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
