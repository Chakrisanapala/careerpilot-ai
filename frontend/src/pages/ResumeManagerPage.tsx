import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Download,
  Edit3,
  Eye,
  FileText,
  RefreshCw,
  Sparkles,
  Star,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";
import type { ResumeItem } from "../types";

const CATEGORIES = [
  "Data Analyst",
  "AI / Machine Learning",
  "Software Developer",
  "Web Developer",
  "Research",
  "Cybersecurity",
  "Cloud & DevOps",
  "General",
];

export const ResumeManagerPage: React.FC = () => {
  const { setActiveResumeId } = useAuth();
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);

  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [selected, setSelected] = useState<ResumeItem | null>(null);
  const [skillGap, setSkillGap] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Upload / Review state
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [pendingTitle, setPendingTitle] = useState("");
  const [pendingCategory, setPendingCategory] = useState("Data Analyst");
  const [previewParsed, setPreviewParsed] = useState<Record<string, unknown> | null>(null);
  const [reviewName, setReviewName] = useState("");
  const [reviewSkills, setReviewSkills] = useState("");
  const [reviewUni, setReviewUni] = useState("");
  const [reviewGrad, setReviewGrad] = useState("");
  const [reviewExp, setReviewExp] = useState("");

  // Replace / Rename / Delete / Preview modal state
  const [replaceTargetId, setReplaceTargetId] = useState<number | null>(null);
  const [renameTarget, setRenameTarget] = useState<ResumeItem | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [renameCategory, setRenameCategory] = useState("General");
  const [deleteTarget, setDeleteTarget] = useState<ResumeItem | null>(null);
  const [pdfPreviewUrl, setPdfPreviewUrl] = useState<string | null>(null);

  const resetUploadInput = () => {
    if (uploadInputRef.current) uploadInputRef.current.value = "";
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [res, sg] = await Promise.all([api.listResumes(), api.skillGaps().catch(() => null)]);
      setResumes(res.items);
      setActiveId(res.active_resume_id);
      setActiveResumeId(res.active_resume_id);
      setSkillGap(sg);
      if (res.items.length > 0) {
        setSelected((prev) => res.items.find((x) => x.id === prev?.id) || res.items.find((x) => x.id === res.active_resume_id) || res.items[0]);
      } else {
        setSelected(null);
      }
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [setActiveResumeId]);

  useEffect(() => {
    load();
  }, [load]);

  const stageFileForReview = async (file: File | null) => {
    resetUploadInput();
    if (!file) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const pv = await api.previewParseResume(fd);
      const p = pv.parsed || {};
      setPendingFile(file);
      setPendingTitle(file.name.replace(/\.(pdf|docx)$/i, "").replace(/[_-]+/g, " "));
      setPreviewParsed(p);
      setReviewName(String(p.candidate_name || ""));
      setReviewSkills(((p.skills as string[]) || []).join(", "));
      setReviewUni(String(p.university || ""));
      setReviewGrad(String(p.graduation_year || ""));
      setReviewExp(((p.experience as string[]) || []).join("\n"));
    } catch (e: unknown) {
      setPendingFile(null);
      setPreviewParsed(null);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmUpload = async () => {
    if (!pendingFile || busy) return;
    setBusy(true);
    setError("");
    try {
      const overrides = {
        candidate_name: reviewName.trim() || null,
        university: reviewUni.trim() || null,
        graduation_year: reviewGrad.trim() || null,
        skills: reviewSkills.split(",").map((s) => s.trim()).filter(Boolean),
        experience: reviewExp.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
      };
      const fd = new FormData();
      fd.append("file", pendingFile);
      fd.append("title", pendingTitle.trim() || pendingFile.name);
      fd.append("category", pendingCategory);
      fd.append("set_active", "true");
      fd.append("manual_overrides_json", JSON.stringify(overrides));
      const created = await api.uploadResume(fd);
      setPendingFile(null);
      setPreviewParsed(null);
      resetUploadInput();
      setNotice(`Uploaded "${created.original_filename}" and recalculated your personalized matches.`);
      await load();
      setSelected(created);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const triggerReplace = (resumeId: number) => {
    setReplaceTargetId(resumeId);
    if (replaceInputRef.current) {
      replaceInputRef.current.value = "";
      replaceInputRef.current.click();
    }
  };

  const handleReplaceFileSelected = async (file: File | null) => {
    if (replaceInputRef.current) replaceInputRef.current.value = "";
    const targetId = replaceTargetId;
    setReplaceTargetId(null);
    if (!file || !targetId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const updated = await api.replaceResume(targetId, fd);
      setNotice(`Replaced resume with "${updated.original_filename}" (v${updated.version ?? 1}) and recalculated matches.`);
      await load();
      setSelected(updated);
    } catch (e: unknown) {
      setError(`Replacement failed — original resume preserved intact. ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleActivate = async (r: ResumeItem) => {
    setBusy(true);
    setError("");
    try {
      await api.activateResume(r.id);
      setNotice(`"${r.original_filename}" is now active. Recommendations recalculated.`);
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleSetDefault = async (r: ResumeItem) => {
    await api.updateResume(r.id, { is_default: true });
    await load();
  };

  const handleRenameSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!renameTarget) return;
    await api.updateResume(renameTarget.id, { title: renameTitle.trim(), category: renameCategory });
    setRenameTarget(null);
    await load();
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    const id = deleteTarget.id;
    setDeleteTarget(null);
    try {
      const res = await api.deleteResume(id);
      setNotice(
        res.archived_for_history
          ? "Resume removed from active list and preserved strictly for past application history."
          : "Resume deleted and matches recalculated."
      );
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const handlePreview = async (r: ResumeItem) => {
    if (r.file_extension === ".pdf") {
      setPdfPreviewUrl(`/api/v1/resumes/${r.id}/download?inline=true`);
    } else {
      window.open(`/api/v1/resumes/${r.id}/download`, "_blank");
    }
  };

  const missingSkills = ((skillGap?.missing_skill_priorities as { skill: string; job_count: number; demand_pct: number }[]) || []).slice(0, 8);

  return (
    <div className="space-y-4 max-w-[1360px]">
      <input
        ref={replaceInputRef}
        type="file"
        accept=".pdf,.docx"
        className="hidden"
        onChange={(e) => handleReplaceFileSelected(e.target.files?.[0] || null)}
      />

      <div>
        <h1 className="page-title">My Resumes</h1>
        <p className="meta-text">
          Upload multiple resumes, re-upload the same filename, replace versions atomically, and review parsed fields before saving.
        </p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-[10px] px-3.5 py-2 text-[12.5px]" style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}>
          {notice}
        </div>
      )}

      {/* Drag & Drop Upload Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragActive(true); }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          stageFileForReview(e.dataTransfer.files?.[0] || null);
        }}
        className="card p-5 border-dashed border-2 text-center space-y-2.5 transition-colors"
        style={{
          borderColor: dragActive ? "var(--pink-accent)" : "var(--border-color)",
          backgroundColor: dragActive ? "var(--bg-secondary)" : "var(--bg-card)",
        }}
      >
        <Upload className="w-6 h-6 mx-auto" style={{ color: "var(--pink-accent)" }} />
        <div>
          <p className="text-[13.5px] font-medium">Drag and drop a PDF or DOCX resume, or browse your computer</p>
          <p className="meta-text">You can review and correct extracted sections before saving. Same filenames are supported safely.</p>
        </div>
        <div className="flex items-center justify-center gap-2">
          <input
            ref={uploadInputRef}
            type="file"
            accept=".pdf,.docx"
            className="hidden"
            onChange={(e) => stageFileForReview(e.target.files?.[0] || null)}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => { resetUploadInput(); uploadInputRef.current?.click(); }}
            className="btn-primary btn-sm"
          >
            <Upload className="w-3.5 h-3.5" /> {busy ? "Reading file..." : "Choose Resume File"}
          </button>
        </div>
      </div>

      {/* Review & Correct Extracted Information Screen */}
      {pendingFile && previewParsed && (
        <div className="card-blush p-5 space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="section-title">Review Extracted Information</h2>
              <p className="meta-text">{pendingFile.name} · Correct any field before saving.</p>
            </div>
            <button type="button" onClick={() => { setPendingFile(null); setPreviewParsed(null); resetUploadInput(); }} className="btn-ghost btn-sm">
              <X className="w-4 h-4" /> Cancel
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="label-text">Resume Label</label>
              <input className="input-field" value={pendingTitle} onChange={(e) => setPendingTitle(e.target.value)} />
            </div>
            <div>
              <label className="label-text">Category</label>
              <select className="input-field" value={pendingCategory} onChange={(e) => setPendingCategory(e.target.value)}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="label-text">Extracted Name (editable)</label>
              <input className="input-field" value={reviewName} onChange={(e) => setReviewName(e.target.value)} />
            </div>
            <div>
              <label className="label-text">University</label>
              <input className="input-field" value={reviewUni} onChange={(e) => setReviewUni(e.target.value)} />
            </div>
            <div>
              <label className="label-text">Graduation Year</label>
              <input className="input-field" value={reviewGrad} onChange={(e) => setReviewGrad(e.target.value)} />
            </div>
            <div className="md:col-span-3">
              <label className="label-text">Extracted Technical Skills (comma-separated)</label>
              <input className="input-field" value={reviewSkills} onChange={(e) => setReviewSkills(e.target.value)} />
            </div>
            <div className="md:col-span-3">
              <label className="label-text">Experience / Internships (one entry per line)</label>
              <textarea className="input-field min-h-[84px]" value={reviewExp} onChange={(e) => setReviewExp(e.target.value)} />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => { setPendingFile(null); setPreviewParsed(null); resetUploadInput(); }} className="btn-secondary">Cancel</button>
            <button type="button" disabled={busy} onClick={handleConfirmUpload} className="btn-primary">
              <CheckCircle2 className="w-4 h-4" /> {busy ? "Saving & Matching..." : "Save & Recalculate Matches"}
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <LoadingBlock rows={4} />
      ) : resumes.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-6 h-6" />}
          title="No resumes uploaded yet"
          description="Upload a PDF or DOCX resume to unlock personalized job matching, recommendations, and skill gap analysis."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* Resume List */}
          <div className="lg:col-span-4 space-y-2.5">
            {resumes.map((r) => {
              const isActive = r.id === activeId;
              const isSel = r.id === selected?.id;
              return (
                <div
                  key={r.id}
                  onClick={() => setSelected(r)}
                  className="rounded-[12px] p-3.5 cursor-pointer border space-y-2 transition-colors"
                  style={{
                    backgroundColor: isSel ? "var(--bg-secondary)" : "var(--bg-card)",
                    borderColor: isSel ? "var(--pink-border-active)" : "var(--border-color)",
                  }}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="card-title truncate flex items-center gap-1.5">
                        {r.is_default && <Star className="w-3.5 h-3.5 text-amber-500 fill-amber-500 shrink-0" />}
                        {r.original_filename}
                      </p>
                      <p className="meta-text truncate">
                        {r.category} · v{r.version ?? 1} · {Math.round(r.file_size_bytes / 1024)} KB
                      </p>
                    </div>
                    {isActive && (
                      <span
                        className="rounded-full px-2 py-0.5 text-[10.5px] font-semibold shrink-0"
                        style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}
                      >
                        Active
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t text-[11.5px]" style={{ borderColor: "var(--divider-color)" }}>
                    <button type="button" onClick={(e) => { e.stopPropagation(); handlePreview(r); }} className="hover:underline inline-flex items-center gap-1">
                      <Eye className="w-3 h-3" /> Preview
                    </button>
                    <button type="button" onClick={(e) => { e.stopPropagation(); triggerReplace(r.id); }} className="hover:underline inline-flex items-center gap-1" style={{ color: "var(--pink-accent)" }}>
                      <RefreshCw className="w-3 h-3" /> Replace
                    </button>
                    <a href={`/api/v1/resumes/${r.id}/download`} onClick={(e) => e.stopPropagation()} className="hover:underline inline-flex items-center gap-1">
                      <Download className="w-3 h-3" /> Download
                    </a>
                    <button type="button" onClick={(e) => { e.stopPropagation(); setDeleteTarget(r); }} className="hover:underline inline-flex items-center gap-1 ml-auto" style={{ color: "var(--status-risk-text)" }}>
                      <Trash2 className="w-3 h-3" /> Delete
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Selected Resume Details + Contextual Skill Gap Analysis */}
          <div className="lg:col-span-8 space-y-4">
            {selected && (
              <div className="card p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2 pb-3 divider-b">
                  <div>
                    <h2 className="section-title">{selected.title}</h2>
                    <p className="meta-text">
                      {selected.original_filename} · {selected.category} · Updated{" "}
                      {selected.updated_at ? new Date(selected.updated_at).toLocaleString() : new Date(selected.created_at).toLocaleString()}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.id !== activeId && (
                      <button type="button" disabled={busy} onClick={() => handleActivate(selected)} className="btn-primary btn-sm">
                        Set Active
                      </button>
                    )}
                    {!selected.is_default && (
                      <button type="button" onClick={() => handleSetDefault(selected)} className="btn-secondary btn-sm">
                        Set Default
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => { setRenameTarget(selected); setRenameTitle(selected.title); setRenameCategory(selected.category); }}
                      className="btn-secondary btn-sm"
                    >
                      <Edit3 className="w-3.5 h-3.5" /> Rename
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 text-[12px] rounded-[10px] p-3" style={{ backgroundColor: "var(--bg-main)" }}>
                  <p><span className="meta-text">Email:</span> {selected.email || "—"}</p>
                  <p><span className="meta-text">Phone:</span> {selected.phone || "—"}</p>
                  <p><span className="meta-text">Location:</span> {selected.location || "—"}</p>
                  <p><span className="meta-text">University:</span> {selected.university || "—"}</p>
                  <p><span className="meta-text">Graduation:</span> {selected.graduation_year || "—"}</p>
                  <p><span className="meta-text">CGPA:</span> {selected.cgpa || "—"}</p>
                </div>

                <div>
                  <h3 className="text-[12px] font-semibold uppercase tracking-wide mb-1.5" style={{ color: "var(--text-muted)" }}>
                    Technical Skills ({selected.skills.length})
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.skills.length === 0 ? (
                      <span className="meta-text">None detected</span>
                    ) : (
                      selected.skills.map((sk) => (
                        <span key={sk} className="rounded-md px-2 py-0.5 text-[11.5px]" style={{ backgroundColor: "var(--pink-secondary)", color: "var(--text-primary)" }}>
                          {sk}
                        </span>
                      ))
                    )}
                  </div>
                </div>

                {([
                  ["Experience", selected.experience],
                  ["Internships", selected.internships || []],
                  ["Education", selected.education],
                  ["Projects", selected.projects],
                  ["Certifications", selected.certifications],
                  ["Achievements", selected.achievements],
                ] as [string, string[]][]).map(([label, items]) => (
                  <div key={label}>
                    <h3 className="text-[12px] font-semibold uppercase tracking-wide mb-1" style={{ color: "var(--text-muted)" }}>
                      {label} ({items.length})
                    </h3>
                    {items.length === 0 ? (
                      <p className="meta-text">No entries detected.</p>
                    ) : (
                      <ul className="list-disc pl-5 text-[12.5px] space-y-1" style={{ color: "var(--text-secondary)" }}>
                        {items.map((it, i) => <li key={i}>{it}</li>)}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Integrated Contextual Skill Gap Analysis */}
            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="section-title flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4" style={{ color: "var(--status-ai-text)" }} /> Skill Gap Analysis
                </h2>
                <span className="meta-text">{Number(skillGap?.jobs_analyzed || 0)} matching job(s) analyzed</span>
              </div>
              {missingSkills.length === 0 ? (
                <p className="meta-text">{String(skillGap?.note || "No recurring missing skills detected yet.")}</p>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {missingSkills.map((sk) => (
                    <div key={sk.skill} className="rounded-[9px] border px-3 py-2 flex items-center justify-between text-[12.5px]" style={{ borderColor: "var(--border-color)" }}>
                      <span className="capitalize font-medium">{sk.skill}</span>
                      <span className="meta-text font-mono">{sk.job_count} jobs ({sk.demand_pct}%)</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Rename Modal */}
      {renameTarget && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <form onSubmit={handleRenameSubmit} className="card p-5 w-full max-w-sm space-y-3">
            <h3 className="section-title">Edit Resume Details</h3>
            <div>
              <label className="label-text">Title</label>
              <input className="input-field" value={renameTitle} onChange={(e) => setRenameTitle(e.target.value)} required />
            </div>
            <div>
              <label className="label-text">Category</label>
              <select className="input-field" value={renameCategory} onChange={(e) => setRenameCategory(e.target.value)}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setRenameTarget(null)} className="btn-secondary btn-sm">Cancel</button>
              <button type="submit" className="btn-primary btn-sm">Save</button>
            </div>
          </form>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="card p-5 w-full max-w-sm space-y-3">
            <h3 className="section-title">Delete Resume?</h3>
            <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
              Delete <strong>{deleteTarget.original_filename}</strong>? Historical application attachments remain preserved safely.
            </p>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setDeleteTarget(null)} className="btn-secondary btn-sm">Cancel</button>
              <button type="button" onClick={handleConfirmDelete} className="btn-danger btn-sm">Delete Resume</button>
            </div>
          </div>
        </div>
      )}

      {/* PDF Inline Preview Modal */}
      {pdfPreviewUrl && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="card w-full max-w-4xl h-[85vh] flex flex-col overflow-hidden">
            <div className="px-4 py-3 flex items-center justify-between divider-b">
              <span className="card-title">Resume Preview</span>
              <button type="button" onClick={() => setPdfPreviewUrl(null)} className="btn-ghost btn-sm">
                <X className="w-4 h-4" /> Close
              </button>
            </div>
            <iframe src={pdfPreviewUrl} title="Resume Preview" className="flex-1 w-full bg-white" />
          </div>
        </div>
      )}
    </div>
  );
};
