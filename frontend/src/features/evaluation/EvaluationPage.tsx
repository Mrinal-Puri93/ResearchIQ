import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Clock, FileCheck2, Gauge, Info, Play, Trash2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartTooltip } from "@/components/ui/chart-tooltip";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { StatCard } from "@/components/ui/stat-card";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type { ArchitectureMode, EvaluationRunResponse } from "@/types/api";

const ALL_ARCHITECTURES: Array<{ id: ArchitectureMode; label: string }> = [
  { id: "vector_only", label: "Basic Vector RAG" },
  { id: "hybrid", label: "Hybrid RAG" },
  { id: "hybrid_reranked", label: "Hybrid + BGE Reranker" },
];

export function EvaluationPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [runName, setRunName] = useState("ResearchIQ Architecture Benchmark");
  const [topK, setTopK] = useState(5);
  const [selectedArchs, setSelectedArchs] = useState<ArchitectureMode[]>([
    "vector_only",
    "hybrid",
    "hybrid_reranked",
  ]);
  const [runRagas, setRunRagas] = useState(true);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);

  const { data: history = [], isLoading, isError, error, refetch } = useQuery({
    queryKey: ["evaluation-runs"],
    queryFn: apiClient.listEvaluationRuns,
    retry: 1,
  });

  const activeRunId = selectedRunId ?? (history[0]?.id ?? null);
  const { data: activeRunDetail } = useQuery({
    queryKey: ["evaluation-run", activeRunId],
    queryFn: () => apiClient.getEvaluationRun(activeRunId!),
    enabled: activeRunId !== null,
  });

  const runMutation = useMutation({
    mutationFn: () =>
      apiClient.runEvaluation({
        name: runName.trim() || "ResearchIQ Benchmark",
        architectures: selectedArchs,
        top_k: topK,
        run_ragas: runRagas,
      }),
    onSuccess: (res: EvaluationRunResponse) => {
      setSelectedRunId(res.id);
      queryClient.invalidateQueries({ queryKey: ["evaluation-runs"] });
      toast({
        title: "Evaluation complete",
        description: `Benchmarked ${res.total_cases} queries across ${res.architectures.length} architecture(s).`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Benchmark failed",
        description: err instanceof Error ? err.message : "Upload & index papers before evaluating",
        variant: "error",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: apiClient.deleteEvaluationRun,
    onSuccess: (_data, deletedId) => {
      if (selectedRunId === deletedId) setSelectedRunId(null);
      queryClient.invalidateQueries({ queryKey: ["evaluation-runs"] });
    },
  });

  const toggleArch = (arch: ArchitectureMode) => {
    setSelectedArchs((prev) =>
      prev.includes(arch)
        ? prev.length > 1
          ? prev.filter((a) => a !== arch)
          : prev
        : [...prev, arch]
    );
  };

  const primaryResult =
    activeRunDetail?.results.find((r) => r.architecture === "hybrid_reranked") ??
    activeRunDetail?.results[activeRunDetail.results.length - 1] ??
    null;

  const comparisonChartData =
    activeRunDetail?.results.map((r) => ({
      architecture: r.label,
      "Recall@K": +(r.retrieval.recall_at_k * 100).toFixed(1),
      "Precision@K": +(r.retrieval.precision_at_k * 100).toFixed(1),
      MRR: +(r.retrieval.mrr * 100).toFixed(1),
      "Citation Correctness": +(r.citation.citation_correctness * 100).toFixed(1),
      "Page Accuracy": +(r.citation.page_reference_accuracy * 100).toFixed(1),
    })) ?? [];

  const latencyChartData =
    activeRunDetail?.results.map((r) => ({
      architecture: r.label,
      "Avg Retrieval (ms)": r.retrieval.avg_retrieval_latency_ms,
      "Avg Total Response (ms)": r.avg_response_latency_ms,
    })) ?? [];

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="RAG Reliability Analytics"
        title="RAG Evaluation & Benchmarks"
        description="Compare retrieval precision, citation faithfulness, and end-to-end latency across pipeline modes."
      />

      {/* Benchmark Runner */}
      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Gauge className="h-4 w-4 text-primary" />
            Run RAG & Retrieval Benchmark
          </CardTitle>
          <CardDescription>
            Measures actual Recall@K, Precision@K, MRR, Citation Correctness, Page Accuracy, Latency, and RAGAS metrics on your corpus
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <Input
              value={runName}
              onChange={(e) => setRunName(e.target.value)}
              placeholder="Benchmark run name"
              className="min-w-[220px] flex-1"
            />
            <Select
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              aria-label="Top K"
            >
              <option value={3}>Top-K = 3</option>
              <option value={5}>Top-K = 5</option>
              <option value={8}>Top-K = 8</option>
            </Select>
            <SimpleTooltip
              label="Run Architecture Benchmark"
              description="Evaluate selected RAG pipelines on real corpus questions and record latency"
            >
              <PrimaryButton
                disabled={runMutation.isPending}
                onClick={() => runMutation.mutate()}
              >
                <Play className="h-4 w-4" />
                {runMutation.isPending ? "Running Evaluation…" : "Run Benchmark"}
              </PrimaryButton>
            </SimpleTooltip>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs">
            <div className="flex flex-wrap gap-2">
              {ALL_ARCHITECTURES.map((arch) => (
                <label
                  key={arch.id}
                  className="flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1"
                >
                  <input
                    type="checkbox"
                    checked={selectedArchs.includes(arch.id)}
                    onChange={() => toggleArch(arch.id)}
                    className="accent-primary"
                  />
                  <span>{arch.label}</span>
                </label>
              ))}
            </div>
            <label className="flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={runRagas}
                onChange={(e) => setRunRagas(e.target.checked)}
                className="accent-primary"
              />
              <span>Run RAGAS LLM-Judge (requires GEMINI_API_KEY)</span>
            </label>
          </div>
        </CardContent>
      </GlassCard>

      {isError ? (
        <ErrorState
          title="Could not load evaluation history"
          description={error instanceof Error ? error.message : "Backend API unavailable."}
          onRetry={() => refetch()}
        />
      ) : isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
          <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
          <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
          <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
        </div>
      ) : !activeRunDetail || !primaryResult ? (
        <EmptyState
          title="No evaluation runs recorded yet"
          description="Upload and index research papers first, then click 'Run Benchmark' to compute real retrieval, citation, latency, and RAGAS metrics."
        />
      ) : (
        <>
          {/* KPI Cards from Actual Evaluation Run */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Faithfulness (RAGAS)"
              value={
                primaryResult.ragas.faithfulness !== null ? (
                  `${(primaryResult.ragas.faithfulness * 100).toFixed(1)}%`
                ) : (
                  <Badge variant="secondary">{primaryResult.ragas.status}</Badge>
                )
              }
              icon={Activity}
              accent="violet"
              description={primaryResult.ragas.error || `Architecture: ${primaryResult.label}`}
              hoverContent={
                <div className="space-y-1.5">
                  <p className="font-semibold">Faithfulness (RAGAS)</p>
                  <p className="text-muted-foreground dark:text-[#A1A1AA]">
                    Measures what fraction of generated answer claims are directly supported by
                    retrieved source chunks via an LLM judge.
                  </p>
                </div>
              }
            />

            <StatCard
              label="Retrieval Performance"
              value={`MRR ${(primaryResult.retrieval.mrr * 100).toFixed(1)}%`}
              icon={Gauge}
              accent="emerald"
              description={`Recall@${activeRunDetail.top_k}: ${(
                primaryResult.retrieval.recall_at_k * 100
              ).toFixed(1)}% • Precision@${activeRunDetail.top_k}: ${(
                primaryResult.retrieval.precision_at_k * 100
              ).toFixed(1)}%`}
              hoverContent={
                <div className="space-y-1.5">
                  <p className="font-semibold">Retrieval Performance</p>
                  <p className="text-muted-foreground dark:text-[#A1A1AA]">
                    Mean Reciprocal Rank (MRR) evaluates first-hit ranking, paired with Recall@
                    {activeRunDetail.top_k} and Precision@{activeRunDetail.top_k}.
                  </p>
                </div>
              }
            />

            <StatCard
              label="Citation Accuracy"
              value={`${(primaryResult.citation.citation_correctness * 100).toFixed(1)}%`}
              icon={FileCheck2}
              accent="blue"
              description={`Page Acc: ${(
                primaryResult.citation.page_reference_accuracy * 100
              ).toFixed(1)}% • Coverage: ${(
                primaryResult.citation.evidence_coverage * 100
              ).toFixed(1)}%`}
              hoverContent={
                <div className="space-y-1.5">
                  <p className="font-semibold">Citation Accuracy</p>
                  <p className="text-muted-foreground dark:text-[#A1A1AA]">
                    Verifies whether inline source tags cite actual retrieved chunks on the right
                    page with expected keyword coverage.
                  </p>
                </div>
              }
            />

            <StatCard
              label="Average Response Time"
              value={`${primaryResult.avg_response_latency_ms.toFixed(0)} ms`}
              icon={Clock}
              accent="amber"
              hoverAlign="end"
              description={`Retrieval avg: ${primaryResult.retrieval.avg_retrieval_latency_ms.toFixed(
                0
              )} ms (p95 ${primaryResult.retrieval.p95_retrieval_latency_ms.toFixed(0)} ms)`}
              hoverContent={
                <div className="space-y-1.5">
                  <p className="font-semibold">Response & Retrieval Latency</p>
                  <p className="text-muted-foreground dark:text-[#A1A1AA]">
                    Average total pipeline time per evaluation query alongside mean and p95
                    retrieval timings.
                  </p>
                </div>
              }
            />
          </div>

          {/* Architecture Comparison Charts */}
          <div className="grid gap-6 lg:grid-cols-2">
            <GlassCard>
              <CardHeader>
                <CardTitle className="text-base">
                  Architecture Quality Comparison (%)
                </CardTitle>
                <CardDescription>
                  Basic Vector RAG vs Hybrid RAG vs Hybrid RAG + BGE Reranker ({activeRunDetail.total_cases} queries)
                </CardDescription>
              </CardHeader>
              <CardContent className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={comparisonChartData}>
                    <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
                    <XAxis dataKey="architecture" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <YAxis domain={[0, 100]} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <Tooltip
                      cursor={{ fill: "rgba(161, 161, 170, 0.08)" }}
                      content={<ChartTooltip unit="%" />}
                    />
                    <Legend />
                    <Bar dataKey="Recall@K" fill="#60A5FA" radius={[3, 3, 0, 0]} activeBar={{ fillOpacity: 0.9, stroke: "hsl(var(--foreground))", strokeWidth: 1.5 }} />
                    <Bar dataKey="MRR" fill="#34D399" radius={[3, 3, 0, 0]} activeBar={{ fillOpacity: 0.9, stroke: "hsl(var(--foreground))", strokeWidth: 1.5 }} />
                    <Bar dataKey="Citation Correctness" fill="#A78BFA" radius={[3, 3, 0, 0]} activeBar={{ fillOpacity: 0.9, stroke: "hsl(var(--foreground))", strokeWidth: 1.5 }} />
                    <Bar dataKey="Page Accuracy" fill="#FBBF24" radius={[3, 3, 0, 0]} activeBar={{ fillOpacity: 0.9, stroke: "hsl(var(--foreground))", strokeWidth: 1.5 }} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </GlassCard>

            <GlassCard>
              <CardHeader>
                <CardTitle className="text-base">Retrieval & Response Latency (ms)</CardTitle>
                <CardDescription>Lower is faster; reflects CPU reranker overhead</CardDescription>
              </CardHeader>
              <CardContent className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={latencyChartData}>
                    <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
                    <XAxis dataKey="architecture" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <YAxis className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <Tooltip
                      cursor={{ fill: "rgba(161, 161, 170, 0.08)" }}
                      content={<ChartTooltip unit=" ms" />}
                    />
                    <Legend />
                    <Bar dataKey="Avg Retrieval (ms)" fill="#A78BFA" radius={[3, 3, 0, 0]} activeBar={{ fillOpacity: 0.9, stroke: "hsl(var(--foreground))", strokeWidth: 1.5 }} />
                    <Bar dataKey="Avg Total Response (ms)" fill="#34D399" radius={[3, 3, 0, 0]} activeBar={{ fillOpacity: 0.9, stroke: "hsl(var(--foreground))", strokeWidth: 1.5 }} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </GlassCard>
          </div>

          {/* Evaluation History */}
          <GlassCard>
            <CardHeader>
              <CardTitle className="text-base">Evaluation History ({history.length})</CardTitle>
              <CardDescription>Click any run to load its metrics and architecture charts</CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-muted-foreground">
                    <th className="pb-3 pr-4 font-medium">Run Name</th>
                    <th className="pb-3 pr-4 font-medium">Cases</th>
                    <th className="pb-3 pr-4 font-medium">Top-K</th>
                    <th className="pb-3 pr-4 font-medium">RAGAS Status</th>
                    <th className="pb-3 pr-4 font-medium">Date</th>
                    <th className="pb-3 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {history.map((item) => (
                    <tr
                      key={item.id}
                      onClick={() => setSelectedRunId(item.id)}
                      className={`cursor-pointer transition-colors duration-150 hover:bg-muted/40 dark:hover:bg-[#1C1C1C] ${
                        activeRunId === item.id ? "bg-primary/5 dark:bg-[#1C1C1C]" : ""
                      }`}
                    >
                      <td className="py-3 pr-4 font-medium">{item.name}</td>
                      <td className="py-3 pr-4 text-muted-foreground">{item.total_cases}</td>
                      <td className="py-3 pr-4 text-muted-foreground">{item.top_k}</td>
                      <td className="py-3 pr-4">
                        <Badge variant="outline">{item.ragas_status}</Badge>
                      </td>
                      <td className="py-3 pr-4 text-muted-foreground">
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                      <td className="py-3 text-right" onClick={(e) => e.stopPropagation()}>
                        <SimpleTooltip label="Delete evaluation run" side="left">
                          <Button
                            variant="ghost"
                            size="icon"
                            onClick={() => deleteMutation.mutate(item.id)}
                            aria-label="Delete evaluation run"
                          >
                            <Trash2 className="h-4 w-4 text-destructive" />
                          </Button>
                        </SimpleTooltip>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </GlassCard>
        </>
      )}

      {/* Methodology & Limitations */}
      <GlassCard>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Info className="h-4 w-4 text-primary" />
            Evaluation Methodology & Limitations
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-1.5 text-xs leading-relaxed text-muted-foreground">
          <p>
            <strong>Retrieval Metrics:</strong> Recall@K measures the proportion of expected ground-truth pages/passages retrieved within top K; Precision@K measures relevant chunk ratio in top K; MRR averages 1/rank of the first relevant chunk.
          </p>
          <p>
            <strong>Citation Metrics:</strong> Citation Correctness verifies that cited passages exist in retrieved context and match expected source papers; Page Reference Accuracy measures exact page alignment; Evidence Coverage checks expected evidence keywords.
          </p>
          <p>
            <strong>Limitations:</strong> RAGAS Faithfulness, Answer Relevancy, Context Precision, and Context Recall require a live LLM judge (`GEMINI_API_KEY`); when absent, those fields remain unpopulated rather than fabricated. Auto-generated benchmark cases reflect only the currently uploaded corpus.
          </p>
        </CardContent>
      </GlassCard>
    </div>
  );
}
