import { useEffect, useMemo, useState } from "react";
import { API_BASE, api, resolveMediaUrl } from "../api";
import type {
  ImageBoxPreset,
  LayoutPreviewResponse,
  PlacedImageBlock,
  PlatformId,
  PlatformInfo,
  PublishResult,
  ScoredImage,
  UploadedMedia,
  WorkflowDetail,
} from "../types";
import { ThreePreview } from "./ThreePreview";

interface LayoutStudioProps {
  run: WorkflowDetail;
  onPublished: () => void;
}

type StudioSubStep = "destination" | "compose" | "publish";
type ToolbarTab = "search" | "uploads";

export function LayoutStudio({ run, onPublished }: LayoutStudioProps) {
  const draft = run.state?.draft;
  const seo = run.state?.seo;
  const outline = run.state?.outline;

  const [subStep, setSubStep] = useState<StudioSubStep>("destination");
  const [toolbarTab, setToolbarTab] = useState<ToolbarTab>("search");

  const [platforms, setPlatforms] = useState<PlatformInfo[]>([]);
  const [selectedPlatformId, setSelectedPlatformId] = useState<PlatformId>(
    (run.state?.platform as PlatformId) || "html"
  );
  const [blocks, setBlocks] = useState<PlacedImageBlock[]>(
    (run.state?.visual_layout as PlacedImageBlock[]) || []
  );
  const [selectedBoxId, setSelectedBoxId] = useState<string | null>(null);

  const [scoredImages, setScoredImages] = useState<ScoredImage[]>([]);
  const [uploads, setUploads] = useState<UploadedMedia[]>([]);
  const [customQuery, setCustomQuery] = useState("");
  const [searchModel, setSearchModel] = useState("ollama/llama3.2:3b");
  const [searching, setSearching] = useState(false);
  const [uploading, setUploading] = useState(false);

  const [preview, setPreview] = useState<LayoutPreviewResponse | null>(null);
  const [show3D, setShow3D] = useState(false);
  const [publishLive, setPublishLive] = useState(false);
  const [confirmPublish, setConfirmPublish] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [posting, setPosting] = useState(false);
  const [publishResult, setPublishResult] = useState<PublishResult | null>(
    (run.state?.publish_result as PublishResult) || null
  );
  const [error, setError] = useState<string | null>(null);

  const [editableBlocks, setEditableBlocks] = useState<string[]>(() => {
    const md: string = draft?.full_markdown || "";
    return md.split("\n\n").filter((p) => p.trim().length > 0);
  });

  useEffect(() => {
    const md: string = draft?.full_markdown || "";
    setEditableBlocks(md.split("\n\n").filter((p) => p.trim().length > 0));
  }, [run.id, draft?.full_markdown]);

  useEffect(() => {
    api.listPlatforms().then(setPlatforms).catch((e) => setError(String(e)));
    api.listUploads().then(setUploads).catch(() => {});
  }, []);

  const currentPlatform = useMemo(
    () => platforms.find((p) => p.id === selectedPlatformId) || null,
    [platforms, selectedPlatformId]
  );

  if (!draft?.full_markdown) {
    return (
      <div className="paper-sheet muted">
        Complete Stage 2 (approve the Outline first) to unlock destination selection, image placement, and publishing.
      </div>
    );
  }

  const handleSearchImages = async () => {
    setSearching(true);
    setError(null);
    try {
      const headings = (outline?.sections || []).map((s: any) => s.heading);
      const res = await api.searchAndScoreImages({
        topic: run.topic,
        section_headings: headings,
        platform: selectedPlatformId,
        custom_query: customQuery.trim() || undefined,
        model: searchModel,
      });
      setScoredImages(res.top_images);
    } catch (e: any) {
      setError(e.message || "Image search failed");
    } finally {
      setSearching(false);
    }
  };

  const handleUploadFile = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const uploaded = await api.uploadImage(file);
      setUploads((prev) => [uploaded, ...prev]);
    } catch (e: any) {
      setError(e.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const addBoxFromPreset = (preset: ImageBoxPreset, afterIndex: number) => {
    const newBox: PlacedImageBlock = {
      box_id: `box_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      after_block_index: afterIndex,
      image_url: "",
      alt_text: "",
      caption: "",
      width_pct: preset.default_width_pct,
      aspect_ratio: preset.aspect_ratio,
      alignment: preset.alignment,
      crop_x: 50,
      crop_y: 50,
      zoom: 1.0,
    };
    setBlocks((prev) => [...prev, newBox]);
    setSelectedBoxId(newBox.box_id);
  };

  const assignImageToActiveBox = (url: string, alt: string) => {
    if (selectedBoxId && blocks.some((b) => b.box_id === selectedBoxId)) {
      updateBox(selectedBoxId, { image_url: url, alt_text: alt });
      return;
    }
    const emptyBox = blocks.find((b) => !b.image_url);
    if (emptyBox) {
      updateBox(emptyBox.box_id, { image_url: url, alt_text: alt });
      setSelectedBoxId(emptyBox.box_id);
      return;
    }
    const defaultPreset = currentPlatform?.allowed_presets[0] || {
      preset_id: "hero",
      label: "Hero",
      aspect_ratio: "16/9",
      default_width_pct: 100,
      alignment: "full" as const,
    };
    const newBox: PlacedImageBlock = {
      box_id: `box_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      after_block_index: -1,
      image_url: url,
      alt_text: alt,
      caption: "",
      width_pct: defaultPreset.default_width_pct,
      aspect_ratio: defaultPreset.aspect_ratio,
      alignment: defaultPreset.alignment,
      crop_x: 50,
      crop_y: 50,
      zoom: 1.0,
    };
    setBlocks((prev) => [...prev, newBox]);
    setSelectedBoxId(newBox.box_id);
  };

  const updateBox = (boxId: string, patch: Partial<PlacedImageBlock>) => {
    setBlocks((prev) => prev.map((b) => (b.box_id === boxId ? { ...b, ...patch } : b)));
  };

  const moveBox = (boxId: string, delta: -1 | 1) => {
    setBlocks((prev) =>
      prev.map((b) => {
        if (b.box_id !== boxId) return b;
        const nextIdx = Math.max(-1, Math.min(editableBlocks.length - 1, b.after_block_index + delta));
        return { ...b, after_block_index: nextIdx };
      })
    );
  };

  const removeBox = (boxId: string) => {
    setBlocks((prev) => prev.filter((b) => b.box_id !== boxId));
    if (selectedBoxId === boxId) setSelectedBoxId(null);
  };

  const handleDropOnZone = (e: React.DragEvent, afterIndex: number) => {
    e.preventDefault();
    const presetJson = e.dataTransfer.getData("application/x-autoblog-preset");
    if (presetJson) {
      const preset = JSON.parse(presetJson) as ImageBoxPreset;
      addBoxFromPreset(preset, afterIndex);
    }
  };

  const handleDropImageOnBox = (e: React.DragEvent, boxId: string) => {
    e.preventDefault();
    e.stopPropagation();
    const imgJson = e.dataTransfer.getData("application/x-autoblog-image");
    if (imgJson) {
      const img = JSON.parse(imgJson) as { url: string; alt: string };
      updateBox(boxId, { image_url: img.url, alt_text: img.alt });
      setSelectedBoxId(boxId);
    }
  };

  const handleSaveAndPreview = async (advanceToPublish = false) => {
    setError(null);
    setSaving(true);
    setSaveMessage(null);
    try {
      const validBlocks = blocks.filter((b) => b.image_url);
      const editedMarkdown = editableBlocks.join("\n\n");
      const res = await api.previewLayout(run.id, selectedPlatformId, validBlocks, editedMarkdown);
      setPreview(res);
      setSaveMessage("Saved updated text and visual layout.");
      onPublished();
      if (advanceToPublish) setSubStep("publish");
    } catch (e: any) {
      setError(e.message || "Preview failed");
    } finally {
      setSaving(false);
    }
  };

  const handlePost = async () => {
    setPosting(true);
    setError(null);
    try {
      const validBlocks = blocks.filter((b) => b.image_url);
      const editedMarkdown = editableBlocks.join("\n\n");
      const res = await api.postArticle(run.id, selectedPlatformId, validBlocks, publishLive, editedMarkdown);
      setPublishResult(res);
      onPublished();
    } catch (e: any) {
      setError(e.message || "Publishing failed");
    } finally {
      setPosting(false);
    }
  };

  const renderBoxCard = (box: PlacedImageBlock) => {
    const allowFloats = currentPlatform?.allow_css_floats ?? true;
    const isSelected = selectedBoxId === box.box_id;
    return (
      <div
        key={box.box_id}
        className={`canvas-box align-${allowFloats ? box.alignment : "center"}`}
        style={{
          width: `${box.width_pct}%`,
          borderColor: isSelected ? "var(--accent)" : "var(--hairline-strong)",
        }}
        onClick={() => setSelectedBoxId(box.box_id)}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => handleDropImageOnBox(e, box.box_id)}
      >
        <div className="canvas-box-head">
          <span>Image Frame ({box.aspect_ratio} • {box.width_pct}%)</span>
          <div className="row-compact">
            <button
              type="button"
              className="btn-ghost"
              aria-label="Move image frame up"
              disabled={box.after_block_index <= -1}
              onClick={(e) => {
                e.stopPropagation();
                moveBox(box.box_id, -1);
              }}
            >
              ↑
            </button>
            <button
              type="button"
              className="btn-ghost"
              aria-label="Move image frame down"
              disabled={box.after_block_index >= editableBlocks.length - 1}
              onClick={(e) => {
                e.stopPropagation();
                moveBox(box.box_id, 1);
              }}
            >
              ↓
            </button>
            <button
              type="button"
              className="btn-ghost"
              aria-label="Remove image frame"
              onClick={(e) => {
                e.stopPropagation();
                removeBox(box.box_id);
              }}
            >
              ✕
            </button>
          </div>
        </div>

        <div
          className="canvas-box-viewport"
          style={{ aspectRatio: box.aspect_ratio.replace("/", " / ") }}
        >
          {box.image_url ? (
            <img
              src={resolveMediaUrl(box.image_url)}
              alt={box.alt_text || "Placed article visual"}
              style={{
                objectPosition: `${box.crop_x}% ${box.crop_y}%`,
                transform: `scale(${box.zoom})`,
              }}
            />
          ) : (
            <div className="canvas-box-empty">
              Drop an image here or click "Use" on any image in the left panel
            </div>
          )}
        </div>

        <div className="canvas-box-controls">
          <label>
            Width: {box.width_pct}%
            <input
              type="range"
              min={25}
              max={100}
              value={box.width_pct}
              onChange={(e) => updateBox(box.box_id, { width_pct: Number(e.target.value) })}
            />
          </label>
          <div className="row-compact">
            <select
              aria-label="Alignment"
              value={box.alignment}
              onChange={(e) => updateBox(box.box_id, { alignment: e.target.value as any })}
            >
              <option value="full">Full Width</option>
              <option value="center">Center</option>
              {allowFloats && <option value="left">Float Left</option>}
              {allowFloats && <option value="right">Float Right</option>}
            </select>
            <select
              aria-label="Aspect Ratio"
              value={box.aspect_ratio}
              onChange={(e) => updateBox(box.box_id, { aspect_ratio: e.target.value })}
            >
              <option value="16/9">16:9 Wide</option>
              <option value="4/3">4:3 Editorial</option>
              <option value="1/1">1:1 Square</option>
              <option value="1000/420">1000×420 Cover</option>
            </select>
          </div>
          {box.image_url && (
            <div className="row-compact">
              <label>
                Zoom
                <input
                  type="range"
                  min={1}
                  max={2.5}
                  step={0.1}
                  value={box.zoom}
                  onChange={(e) => updateBox(box.box_id, { zoom: Number(e.target.value) })}
                />
              </label>
              <label>
                Pan X
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={box.crop_x}
                  onChange={(e) => updateBox(box.box_id, { crop_x: Number(e.target.value) })}
                />
              </label>
              <label>
                Pan Y
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={box.crop_y}
                  onChange={(e) => updateBox(box.box_id, { crop_y: Number(e.target.value) })}
                />
              </label>
            </div>
          )}
          <input
            type="text"
            aria-label="Image caption"
            placeholder="Add an editorial caption (optional)"
            value={box.caption}
            onChange={(e) => updateBox(box.box_id, { caption: e.target.value })}
          />
        </div>
      </div>
    );
  };

  return (
    <div className="stack">
      {/* Sub-step Switcher */}
      <div className="studio-steps-bar" role="tablist" aria-label="Layout and publishing steps">
        <button
          type="button"
          role="tab"
          aria-selected={subStep === "destination"}
          className={`studio-step-pill ${subStep === "destination" ? "active" : ""}`}
          onClick={() => setSubStep("destination")}
        >
          1. Destination & Rules
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subStep === "compose"}
          className={`studio-step-pill ${subStep === "compose" ? "active" : ""}`}
          onClick={() => setSubStep("compose")}
        >
          2. Edit Text & Place Images
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subStep === "publish"}
          className={`studio-step-pill ${subStep === "publish" ? "active" : ""}`}
          onClick={() => {
            if (!preview) handleSaveAndPreview(true);
            else setSubStep("publish");
          }}
        >
          3. Final Review & Publish
        </button>
      </div>

      {error && (
        <div className="banner banner-err" role="alert">
          <span>{error}</span>
        </div>
      )}

      {/* Sub-step 1: Destination Selection */}
      {subStep === "destination" && (
        <section className="paper-sheet">
          <h2 className="section-title">Choose Where to Publish or Export</h2>
          <p className="muted">
            Layout presets, aspect ratios, and image rules adapt automatically to your chosen destination.
          </p>

          <label className="field-label" style={{ maxWidth: "420px", marginTop: "0.75rem" }}>
            Target Blog Platform
            <select
              value={selectedPlatformId}
              onChange={(e) => setSelectedPlatformId(e.target.value as PlatformId)}
            >
              {platforms.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} — {p.is_export_only ? "Local Export" : p.connected ? "Connected" : "Needs .env Key"}
                </option>
              ))}
            </select>
          </label>

          {currentPlatform && (
            <div className="guardrails-note" style={{ marginTop: "1rem" }}>
              <strong>{currentPlatform.name} Guidelines</strong>
              <ul>
                {currentPlatform.rules_summary.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="row-compact" style={{ marginTop: "1.25rem", justifyContent: "flex-end" }}>
            <button type="button" className="btn-primary" onClick={() => setSubStep("compose")}>
              Next: Edit Text & Place Images →
            </button>
          </div>
        </section>
      )}

      {/* Sub-step 2: Visual Layout & Text Editor */}
      {subStep === "compose" && (
        <>
          <div className="studio-grid">
            <aside className="studio-toolbar" aria-label="Visual assets toolbar">
              <div>
                <strong style={{ fontSize: "0.9rem" }}>Add Image Frame</strong>
                <p className="small muted">Drag onto canvas or click + Insert.</p>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
                {(currentPlatform?.allowed_presets || []).map((preset) => (
                  <div
                    key={preset.preset_id}
                    className="preset-card"
                    draggable
                    onDragStart={(e) =>
                      e.dataTransfer.setData("application/x-autoblog-preset", JSON.stringify(preset))
                    }
                  >
                    <div>
                      <strong>{preset.label}</strong>
                      <span>{preset.aspect_ratio} • {preset.default_width_pct}%</span>
                    </div>
                    <button
                      type="button"
                      className="btn-secondary"
                      style={{ padding: "0.3rem 0.6rem", fontSize: "0.76rem" }}
                      onClick={() => addBoxFromPreset(preset, -1)}
                    >
                      + Insert
                    </button>
                  </div>
                ))}
              </div>

              <div className="tool-tabs" role="tablist">
                <button
                  type="button"
                  role="tab"
                  aria-selected={toolbarTab === "search"}
                  className={toolbarTab === "search" ? "active" : ""}
                  onClick={() => setToolbarTab("search")}
                >
                  Find Images
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={toolbarTab === "uploads"}
                  className={toolbarTab === "uploads" ? "active" : ""}
                  onClick={() => setToolbarTab("uploads")}
                >
                  My Uploads ({uploads.length})
                </button>
              </div>

              {toolbarTab === "search" && (
                <>
                  <input
                    type="text"
                    aria-label="Custom image search query"
                    placeholder="Custom search query (optional)"
                    value={customQuery}
                    onChange={(e) => setCustomQuery(e.target.value)}
                  />
                  <select
                    aria-label="Image scoring model"
                    value={searchModel}
                    onChange={(e) => setSearchModel(e.target.value)}
                  >
                    <option value="ollama/llama3.2:3b">Local Scorer (Ollama)</option>
                    <option value="gemini/gemini-3.5-flash">Cloud Scorer (Gemini)</option>
                  </select>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={handleSearchImages}
                    disabled={searching}
                  >
                    {searching ? "Searching & Scoring..." : "Search & Score Images"}
                  </button>

                  {scoredImages.length === 0 && !searching && (
                    <p className="small muted">
                      Click Search to find and rank topic-relevant images for {currentPlatform?.name}.
                    </p>
                  )}

                  {scoredImages.map((img) => (
                    <div
                      key={img.id}
                      className="thumb-card"
                      draggable
                      onDragStart={(e) =>
                        e.dataTransfer.setData(
                          "application/x-autoblog-image",
                          JSON.stringify({ url: img.url, alt: img.description })
                        )
                      }
                    >
                      <img src={img.thumb_url} alt={img.description} />
                      <div className="thumb-body">
                        <div className="row-compact" style={{ justifyContent: "space-between" }}>
                          <span className="badge badge-ok">{img.overall_score}/10 • {img.suggested_slot}</span>
                          <button
                            type="button"
                            className="btn-secondary"
                            style={{ padding: "0.2rem 0.55rem", fontSize: "0.75rem" }}
                            onClick={() => assignImageToActiveBox(img.url, img.description)}
                          >
                            Use
                          </button>
                        </div>
                        <span className="small muted">{img.rationale}</span>
                      </div>
                    </div>
                  ))}
                </>
              )}

              {toolbarTab === "uploads" && (
                <>
                  <label className="field-label">
                    Upload Image (PNG, JPG, WebP)
                    <input
                      type="file"
                      accept="image/*"
                      disabled={uploading}
                      onChange={(e) => handleUploadFile(e.target.files?.[0])}
                    />
                  </label>
                  {uploads.length === 0 && (
                    <p className="small muted">No uploaded images yet.</p>
                  )}
                  {uploads.map((u) => (
                    <div
                      key={u.id}
                      className="thumb-card"
                      draggable
                      onDragStart={(e) =>
                        e.dataTransfer.setData(
                          "application/x-autoblog-image",
                          JSON.stringify({ url: u.url, alt: u.filename })
                        )
                      }
                    >
                      <img src={resolveMediaUrl(u.url)} alt={u.filename} />
                      <div className="thumb-body">
                        <div className="row-compact" style={{ justifyContent: "space-between" }}>
                          <span className="small">{u.filename}</span>
                          <button
                            type="button"
                            className="btn-secondary"
                            style={{ padding: "0.2rem 0.55rem", fontSize: "0.75rem" }}
                            onClick={() => assignImageToActiveBox(u.url, u.filename)}
                          >
                            Use
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </>
              )}
            </aside>

            <section className="newspaper-sheet" aria-label="Editable article canvas">
              <div className="newspaper-masthead">
                <span>{currentPlatform?.name || selectedPlatformId} Layout</span>
                <span>{seo?.seo_title || draft.title}</span>
              </div>

              <div
                className="drop-zone"
                onDragOver={(e) => {
                  e.preventDefault();
                  e.currentTarget.classList.add("drag-over");
                }}
                onDragLeave={(e) => e.currentTarget.classList.remove("drag-over")}
                onDrop={(e) => {
                  e.currentTarget.classList.remove("drag-over");
                  handleDropOnZone(e, -1);
                }}
              >
                + Drop Cover / Hero Image Box Here
              </div>
              {blocks.filter((b) => b.after_block_index === -1).map(renderBoxCard)}

              {editableBlocks.map((para, idx) => {
                const trimmed = para.trim();
                const headingCls = trimmed.startsWith("# ")
                  ? "is-h1"
                  : trimmed.startsWith("## ")
                  ? "is-h2"
                  : trimmed.startsWith("### ")
                  ? "is-h3"
                  : "";
                return (
                  <div key={idx}>
                    <div className="editable-block-row">
                      <textarea
                        aria-label={`Article block ${idx + 1}`}
                        className={`canvas-text-editor ${headingCls}`}
                        rows={Math.max(2, Math.ceil(para.length / 78))}
                        value={para}
                        onChange={(e) => {
                          const next = [...editableBlocks];
                          next[idx] = e.target.value;
                          setEditableBlocks(next);
                        }}
                      />
                      <div style={{ display: "flex", flexDirection: "column", gap: "0.15rem" }}>
                        <button
                          type="button"
                          className="btn-ghost"
                          aria-label={`Insert paragraph after block ${idx + 1}`}
                          onClick={() => {
                            const next = [...editableBlocks];
                            next.splice(idx + 1, 0, "New paragraph text...");
                            setEditableBlocks(next);
                          }}
                        >
                          +
                        </button>
                        {editableBlocks.length > 1 && (
                          <button
                            type="button"
                            className="btn-ghost"
                            aria-label={`Delete block ${idx + 1}`}
                            onClick={() => setEditableBlocks(editableBlocks.filter((_, i) => i !== idx))}
                          >
                            ✕
                          </button>
                        )}
                      </div>
                    </div>
                    {blocks.filter((b) => b.after_block_index === idx).map(renderBoxCard)}
                    <div
                      className="drop-zone"
                      onDragOver={(e) => {
                        e.preventDefault();
                        e.currentTarget.classList.add("drag-over");
                      }}
                      onDragLeave={(e) => e.currentTarget.classList.remove("drag-over")}
                      onDrop={(e) => {
                        e.currentTarget.classList.remove("drag-over");
                        handleDropOnZone(e, idx);
                      }}
                    >
                      + Drop Image Box After Block {idx + 1}
                    </div>
                  </div>
                );
              })}

              <div className="row-compact" style={{ justifyContent: "space-between", marginTop: "1.25rem", clear: "both" }}>
                <button type="button" className="btn-secondary" onClick={() => handleSaveAndPreview(false)} disabled={saving}>
                  {saving ? "Saving..." : "Save Draft Edits"}
                </button>
                <button type="button" className="btn-primary" onClick={() => handleSaveAndPreview(true)} disabled={saving}>
                  {saving ? "Rendering..." : "Save & Review Final Post →"}
                </button>
              </div>
              {saveMessage && <div className="banner banner-ok">{saveMessage}</div>}
            </section>
          </div>
        </>
      )}

      {/* Sub-step 3: Final Review & Publish */}
      {subStep === "publish" && (
        <section className="paper-sheet">
          <div className="row-compact" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <h2 className="section-title" style={{ margin: 0 }}>
              Final Review for {currentPlatform?.name || selectedPlatformId}
            </h2>
            <div className="row-compact">
              {preview && (
                <>
                  <a
                    className="btn-secondary"
                    href={`data:text/html;charset=utf-8,${encodeURIComponent(
                      preview.final_html.replaceAll('src="/media/', `src="${API_BASE}/media/`)
                    )}`}
                    download={`${seo?.slug || "autoblog-post"}.html`}
                  >
                    Download HTML
                  </a>
                  <a
                    className="btn-secondary"
                    href={`data:text/markdown;charset=utf-8,${encodeURIComponent(preview.final_markdown)}`}
                    download={`${seo?.slug || "autoblog-post"}.md`}
                  >
                    Download Markdown
                  </a>
                </>
              )}
              <button type="button" className="btn-secondary" onClick={() => setShow3D((v) => !v)}>
                {show3D ? "Hide 3D Mockup" : "Inspect 3D Mockup"}
              </button>
            </div>
          </div>

          {show3D && (
            <ThreePreview
              title={seo?.seo_title || draft.title}
              heroUrl={blocks.find((b) => b.after_block_index === -1)?.image_url || null}
              paragraphs={editableBlocks}
              wordCount={editableBlocks.join(" ").split(/\s+/).filter(Boolean).length}
              imageCount={blocks.filter((b) => b.image_url).length}
            />
          )}

          {preview ? (
            <iframe
              title="Final Article Preview"
              srcDoc={preview.final_html.replaceAll('src="/media/', `src="${API_BASE}/media/`)}
              className="preview-iframe"
            />
          ) : (
            <p className="muted">Rendering preview...</p>
          )}

          <div className="gate-panel" style={{ marginTop: "1.25rem" }}>
            <div className="gate-head">
              <h3>Ready to {currentPlatform?.is_export_only ? "Export" : `Post to ${currentPlatform?.name}`}</h3>
              <p>Files are also archived in your local <code>exports/</code> folder and saved to version history.</p>
            </div>
            <div className="gate-footer">
              <div className="row-compact">
                {!currentPlatform?.is_export_only && (
                  <label className="checkbox-inline">
                    <input
                      type="checkbox"
                      checked={publishLive}
                      onChange={(e) => setPublishLive(e.target.checked)}
                    />
                    Publish live immediately (uncheck to save as draft on {currentPlatform?.name})
                  </label>
                )}
                <label className="checkbox-inline">
                  <input
                    type="checkbox"
                    checked={confirmPublish}
                    onChange={(e) => setConfirmPublish(e.target.checked)}
                  />
                  I reviewed the final article and confirm posting
                </label>
              </div>
              <button
                type="button"
                className="btn-primary"
                disabled={!confirmPublish || posting}
                onClick={handlePost}
              >
                {posting
                  ? "Publishing..."
                  : currentPlatform?.is_export_only
                  ? `Finalize ${currentPlatform.name}`
                  : `Post to ${currentPlatform?.name || selectedPlatformId}`}
              </button>
            </div>
          </div>

          {publishResult && (
            <div className="banner banner-ok" role="status">
              <span>
                <strong>{publishResult.status.toUpperCase()}</strong> ({publishResult.platform})
                {publishResult.published_url && (
                  <>
                    {" "}
                    —{" "}
                    <a href={publishResult.published_url} target="_blank" rel="noreferrer">
                      {publishResult.published_url}
                    </a>
                  </>
                )}
              </span>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
