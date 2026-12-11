import type {
  LayoutPreviewResponse,
  PlacedImageBlock,
  PlatformId,
  PlatformInfo,
  PublishResult,
  ScoredImage,
  UploadedMedia,
  WorkflowDetail,
  WorkflowSummary,
} from "./types";

export const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<{ status: string; providers: Record<string, boolean> }>("/health"),
  listWorkflows: () => req<WorkflowSummary[]>("/api/v1/workflows"),
  getWorkflow: (id: string) => req<WorkflowDetail>(`/api/v1/workflows/${id}`),
  startWorkflow: (payload: Record<string, unknown>) =>
    req<WorkflowDetail>("/api/v1/workflows/start", { method: "POST", body: JSON.stringify(payload) }),
  approveCheckpoint: (id: string, payload: Record<string, unknown>) =>
    req<WorkflowDetail>(`/api/v1/workflows/${id}/approve`, { method: "POST", body: JSON.stringify(payload) }),
  listPlatforms: () => req<PlatformInfo[]>("/api/v1/publishing/platforms"),
  searchAndScoreImages: (payload: {
    topic: string;
    section_headings: string[];
    platform: PlatformId;
    custom_query?: string;
    model?: string;
  }) =>
    req<{ query_used: string; top_images: ScoredImage[]; rejected_images: ScoredImage[] }>(
      "/api/v1/publishing/images/search-and-score",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  listUploads: () => req<UploadedMedia[]>("/api/v1/media/uploads"),
  uploadImage: async (file: File): Promise<UploadedMedia> => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_BASE}/api/v1/media/upload`, { method: "POST", body: form });
    if (!res.ok) throw new Error(await res.text());
    return res.json() as Promise<UploadedMedia>;
  },
  previewLayout: (
    runId: string,
    platform: PlatformId,
    blocks: PlacedImageBlock[],
    editedMarkdown?: string
  ) =>
    req<LayoutPreviewResponse>(`/api/v1/publishing/${runId}/preview-layout`, {
      method: "POST",
      body: JSON.stringify({ platform, blocks, edited_markdown: editedMarkdown }),
    }),
  postArticle: (
    runId: string,
    platform: PlatformId,
    blocks: PlacedImageBlock[],
    publishLive: boolean,
    editedMarkdown?: string
  ) =>
    req<PublishResult>(`/api/v1/publishing/${runId}/post`, {
      method: "POST",
      body: JSON.stringify({
        platform,
        blocks,
        edited_markdown: editedMarkdown,
        publish_live: publishLive,
        confirm_publish: true,
      }),
    }),
};

export function resolveMediaUrl(url: string): string {
  if (!url) return "";
  if (url.startsWith("http://") || url.startsWith("https://")) return url;
  return `${API_BASE}${url}`;
}
