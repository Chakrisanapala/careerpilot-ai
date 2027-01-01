import React, { useEffect, useState } from "react";
import { Download, FileText, Star, Trash2, Upload } from "lucide-react";
import { api } from "../api/client";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { ResumeItem } from "../types";

export const ResumeManagerPage: React.FC = () => {
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [engineInfo, setEngineInfo] = useState<{ active_engine: string; installed: boolean; model_name: string; install_hint: string | null } | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("Software Engineering");
  const [isDefault, setIsDefault] = useState(false);
  const [selected, setSelected] = useState<ResumeItem | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.listResumes();
      setResumes(res.items);
      setEngineInfo(res.engine_status);
      if (res.items.length > 0 && !selected) setSelected(res.items[0]);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (title.trim()) fd.append("title", title.trim());
      fd.append("category", category);
      fd.append("is_default", String(isDefault));
      const created = await api.uploadResume(fd);
      setFile(null);
      setTitle("");
      setIsDefault(false);
      await load();
      setSelected(created);
    } catch (err: unknown) {
      setError((err as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const handleSetDefault = async (r: ResumeItem) => {
    await api.updateResume(r.id, { is_default: true });
    await load();
  };

  const handleDelete = async (r: ResumeItem) => {
    await api.deleteResume(r.id);
    if (selected?.id === r.id) setSelected(null);
    await load();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[20px] font-semibold tracking-tight">Resume Manager</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Upload multiple PDF or DOCX resumes across domains for automatic parsing and explainable job matching.
        </p>
      </div>

      {engineInfo && (
        <div className="rounded-xl border border-[#EDE4E7] dark:border-[#322A2E] bg-white dark:bg-[#1E1A1D] px-4 py-3 text-xs text-[#52605B] dark:text-[#C8BEC2] flex flex-wrap items-center justify-between gap-2">
          <span>
            Matching Engine: <code className="font-mono font-semibold text-[#B84468] dark:text-[#E28AA5]">{engineInfo.active_engine}</code>
          </span>
          {engineInfo.install_hint && <span className="text-[#68716E]">{engineInfo.install_hint}</span>}
        </div>
      )}

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      <form onSubmit={handleUpload} className="card p-5 space-y-4">
        <h2 className="text-sm font-semibold">Upload Resume (PDF or DOCX, validated by magic bytes)</h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
          <div>
            <label className="label-text">Resume File *</label>
            <input
              type="file"
              accept=".pdf,.docx"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="input-field py-1.5"
            />
          </div>
          <div>
            <label className="label-text">Label / Title</label>
            <input className="input-field" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Backend Python Resume" />
          </div>
          <div>
            <label className="label-text">Category</label>
            <select className="input-field" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option>Software Engineering</option>
              <option>Data & AI</option>
              <option>Cybersecurity</option>
              <option>Cloud & DevOps</option>
              <option>Product & Design</option>
              <option>Marketing & Growth</option>
              <option>Finance & Accounting</option>
              <option>General</option>
            </select>
          </div>
          <div className="flex items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 text-xs text-[#52605B] dark:text-[#C8BEC2]">
              <input type="checkbox" checked={isDefault} onChange={(e) => setIsDefault(e.target.checked)} />
              Default
            </label>
            <button type="submit" disabled={uploading || !file} className="btn-primary">
              <Upload className="w-4 h-4" />
              {uploading ? "Parsing..." : "Upload"}
            </button>
          </div>
        </div>
      </form>

      {loading ? (
        <LoadingBlock rows={4} />
      ) : resumes.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-6 h-6" />}
          title="No resumes uploaded yet"
          description="Upload your PDF or DOCX resume to extract skills, education, projects, and match against live opportunities."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="space-y-3">
            {resumes.map((r) => (
              <div
                key={r.id}
                onClick={() => setSelected(r)}
                className={`card p-4 cursor-pointer transition-colors ${
                  selected?.id === r.id ? "border-[#E4B7C4] ring-1 ring-[#B84468]/20" : "hover:border-slate-300 dark:hover:border-slate-700"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold flex items-center gap-1.5">
                      {r.is_default && <Star className="w-3.5 h-3.5 text-amber-500 fill-amber-500" />}
                      {r.title}
                    </p>
                    <p className="text-xs text-[#68716E] mt-0.5">{r.category} · {r.file_extension.toUpperCase()} · {Math.round(r.file_size_bytes / 1024)} KB</p>
                  </div>
                </div>
                <div className="flex items-center gap-2 mt-3 pt-2 border-t border-[#F0E8EB] dark:border-[#322A2E] text-xs">
                  {!r.is_default && (
                    <button onClick={(e) => { e.stopPropagation(); handleSetDefault(r); }} className="text-[#B84468] dark:text-[#E28AA5] hover:underline">
                      Set Default
                    </button>
                  )}
                  <a
                    href={`/api/v1/resumes/${r.id}/download`}
                    onClick={(e) => e.stopPropagation()}
                    className="inline-flex items-center gap-1 text-[#68716E] hover:text-slate-800 dark:hover:text-slate-200 ml-auto"
                  >
                    <Download className="w-3.5 h-3.5" /> Download
                  </a>
                  <button
                    onClick={(e) => { e.stopPropagation(); handleDelete(r); }}
                    className="text-rose-600 hover:underline inline-flex items-center gap-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Delete
                  </button>
                </div>
              </div>
            ))}
          </div>

          {selected && (
            <div className="card p-5 lg:col-span-2 space-y-4">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-lg font-semibold">{selected.candidate_name || selected.title}</h2>
                  <p className="text-xs text-[#68716E] font-mono">{selected.original_filename}</p>
                </div>
                <span className="rounded-full bg-[#FBECEF] dark:bg-[#3A252D] text-[#963353] dark:text-[#F5E1E6] px-3 py-1 text-xs font-medium">
                  {selected.category}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs bg-[#FFF5F7] dark:bg-[#2B1E23] rounded-lg p-3">
                <p><span className="text-[#68716E]">Email:</span> {selected.email || "—"}</p>
                <p><span className="text-[#68716E]">Phone:</span> {selected.phone || "—"}</p>
                <p className="truncate"><span className="text-[#68716E]">LinkedIn:</span> {selected.linkedin_url || "—"}</p>
                <p className="truncate"><span className="text-[#68716E]">GitHub:</span> {selected.github_url || "—"}</p>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-[#68716E] mb-2">Extracted Skills ({selected.skills.length})</h3>
                <div className="flex flex-wrap gap-1.5">
                  {selected.skills.length === 0 ? <span className="text-xs text-slate-400">None detected</span> : selected.skills.map((s) => (
                    <span key={s} className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs">{s}</span>
                  ))}
                </div>
              </div>

              {([
                ["Education", selected.education],
                ["Experience", selected.experience],
                ["Projects", selected.projects],
                ["Certifications", selected.certifications],
                ["Achievements", selected.achievements],
              ] as [string, string[]][]).map(([label, items]) => (
                <div key={label}>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[#68716E] mb-1">{label}</h3>
                  {items.length === 0 ? (
                    <p className="text-xs text-slate-400">No entries detected in this section.</p>
                  ) : (
                    <ul className="list-disc pl-5 text-xs space-y-1 text-slate-700 dark:text-[#C8BEC2]">
                      {items.map((it, idx) => <li key={idx}>{it}</li>)}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
