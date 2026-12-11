export type PlatformId = "devto" | "hashnode" | "ghost" | "wordpress" | "markdown" | "html";

export interface ImageBoxPreset {
  preset_id: string;
  label: string;
  aspect_ratio: string;
  default_width_pct: number;
  alignment: "full" | "center" | "left" | "right";
}

export interface PlatformInfo {
  id: PlatformId;
  name: string;
  connected: boolean;
  is_export_only: boolean;
  cover_aspect_ratio: string;
  allow_css_floats: boolean;
  max_inline_images: number;
  max_tags: number;
  allowed_presets: ImageBoxPreset[];
  rules_summary: string[];
}

export interface ScoredImage {
  id: string;
  url: string;
  thumb_url: string;
  description: string;
  source_provider: string;
  orientation: string;
  relevance_score: number;
  platform_fit_score: number;
  overall_score: number;
  fits_blog: boolean;
  suggested_slot: "hero" | "inline" | "reject";
  suggested_section: string;
  rationale: string;
}

export interface UploadedMedia {
  id: string;
  filename: string;
  url: string;
  size_bytes: number;
}

export interface PlacedImageBlock {
  box_id: string;
  after_block_index: number;
  image_url: string;
  alt_text: string;
  caption: string;
  width_pct: number;
  aspect_ratio: string;
  alignment: "full" | "center" | "left" | "right";
  crop_x: number;
  crop_y: number;
  zoom: number;
}

export interface WorkflowSummary {
  id: string;
  topic: string;
  status: string;
  current_stage: string;
  total_tokens: number;
  total_cost_usd: number;
  created_at: string;
  updated_at: string;
}

export interface WorkflowDetail {
  id: string;
  topic: string;
  status: string;
  current_stage: string;
  total_tokens: number;
  total_cost_usd: number;
  error_message: string | null;
  state: Record<string, any>;
  logs: Array<{
    agent_name: string;
    status: string;
    total_tokens: number;
    estimated_cost_usd: number;
    duration_ms: number;
    error: string | null;
    created_at: string;
  }>;
}

export interface LayoutPreviewResponse {
  platform: PlatformId;
  hero_url: string | null;
  final_markdown: string;
  final_html: string;
}

export interface PublishResult {
  platform: PlatformId;
  status: string;
  published_url: string | null;
  external_id: string | null;
  final_markdown: string;
  final_html: string;
}
