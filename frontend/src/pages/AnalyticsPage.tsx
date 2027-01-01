import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Cpu } from "lucide-react";
import { api } from "../api/client";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";

interface NameCount { name: string; count: number; }
interface EvalModel {
  model_name: string;
  precision: number;
  recall: number;
  f1_score: number;
  roc_auc: number | null;
  false_negative_rate: number;
  confusion_matrix: number[][];
  test_rows: number;
}

export const AnalyticsPage: React.FC = () => {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      setData(await api.analytics());
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleTrain = async () => {
    setTraining(true);
    setError("");
    try {
      await api.trainFraudModel({ test_size: 0.2, random_state: 42 });
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setTraining(false);
    }
  };

  if (loading) return <LoadingBlock rows={6} />;
  if (!data) return <ErrorBanner message={error || "Failed to load analytics."} />;

  const byDomain = (data.by_domain as NameCount[]) || [];
  const bySource = (data.by_source as NameCount[]) || [];
  const funnel = (data.application_funnel as { status: string; count: number }[]) || [];
  const matchDist = (data.match_score_distribution as { range: string; count: number }[]) || [];
  const ml = data.ml_evaluation as {
    dataset_present: boolean;
    dataset_path: string;
    model_trained: boolean;
    instructions: string | null;
    latest_evaluation: { dataset_name: string; dataset_rows: number; selected_model: string; trained_at: string; models: EvalModel[] } | null;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[20px] font-semibold tracking-tight">Analytics & ML Evaluation</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Aggregations strictly from real database rows and genuine held-out test evaluations.
        </p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5">
          <h2 className="text-sm font-semibold mb-4">Discovered Jobs by Domain</h2>
          {byDomain.length === 0 ? <p className="text-xs text-[#68716E] py-10 text-center">No jobs yet.</p> : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={byDomain} margin={{ bottom: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-20} textAnchor="end" interval={0} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#B84468" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold mb-4">Jobs by Discovery Source</h2>
          {bySource.length === 0 ? <p className="text-xs text-[#68716E] py-10 text-center">No jobs yet.</p> : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={bySource}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#8B6CC1" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold mb-4">Application Pipeline Funnel</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnel} margin={{ bottom: 35 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="status" tick={{ fontSize: 9 }} angle={-30} textAnchor="end" interval={0} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2C9A6E" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold mb-4">Resume Match Score Distribution</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={matchDist}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="range" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4C78C4" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Honest Fraud ML Evaluation Panel */}
      <div className="card p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Cpu className="w-5 h-5 text-[#B84468] dark:text-[#E28AA5]" />
            <div>
              <h2 className="text-base font-semibold">EMSCAD Fraud Classifier Evaluation</h2>
              <p className="text-xs text-[#68716E]">Held-out stratified test metrics — never fabricated.</p>
            </div>
          </div>
          <button onClick={handleTrain} disabled={training || !ml.dataset_present} className="btn-primary text-xs">
            {training ? "Training Models..." : "Train & Evaluate on EMSCAD"}
          </button>
        </div>

        {!ml.dataset_present && (
          <div className="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/30 p-4 text-xs text-amber-900 dark:text-amber-200">
            {ml.instructions}
          </div>
        )}

        {ml.latest_evaluation ? (
          <div className="space-y-4">
            <p className="text-xs text-[#68716E]">
              Dataset: <span className="font-mono">{ml.latest_evaluation.dataset_name}</span> ({ml.latest_evaluation.dataset_rows} rows) · Selected model: <strong className="font-mono">{ml.latest_evaluation.selected_model}</strong> · Trained {new Date(ml.latest_evaluation.trained_at).toLocaleString()}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left border-b border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]">
                    <th className="py-2 pr-3 font-medium">Model</th>
                    <th className="py-2 px-3 font-medium">Precision</th>
                    <th className="py-2 px-3 font-medium">Recall</th>
                    <th className="py-2 px-3 font-medium">F1-Score</th>
                    <th className="py-2 px-3 font-medium">ROC-AUC</th>
                    <th className="py-2 px-3 font-medium">False-Neg Rate</th>
                    <th className="py-2 pl-3 font-medium">Confusion Matrix [[TN,FP],[FN,TP]]</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427] font-mono">
                  {ml.latest_evaluation.models.map((m) => (
                    <tr key={m.model_name}>
                      <td className="py-2 pr-3 font-semibold">{m.model_name}</td>
                      <td className="py-2 px-3">{m.precision.toFixed(4)}</td>
                      <td className="py-2 px-3">{m.recall.toFixed(4)}</td>
                      <td className="py-2 px-3">{m.f1_score.toFixed(4)}</td>
                      <td className="py-2 px-3">{m.roc_auc !== null ? m.roc_auc.toFixed(4) : "n/a"}</td>
                      <td className="py-2 px-3">{m.false_negative_rate.toFixed(4)}</td>
                      <td className="py-2 pl-3">{JSON.stringify(m.confusion_matrix)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : ml.dataset_present ? (
          <p className="text-xs text-[#68716E]">Dataset detected. Click "Train & Evaluate on EMSCAD" to run real evaluation.</p>
        ) : null}
      </div>
    </div>
  );
};
