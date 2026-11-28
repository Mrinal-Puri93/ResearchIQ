import { useMemo, useState } from "react";
import { Activity, FileSearch, GitCompareArrows, Network } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartTooltip } from "@/components/ui/chart-tooltip";
import { GlassCard } from "@/components/ui/glass-card";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { SimpleTooltip } from "@/components/ui/tooltip";
import type {
  AgentRunSummary,
  EvaluationHistoryItem,
  GraphStatusResponse,
  GraphViewResponse,
  PaperComparisonResult,
  ResearchGapResult,
} from "@/types/api";

const TOPIC_PALETTE = ["#A78BFA", "#34D399", "#60A5FA", "#FBBF24", "#EC4899", "#2DD4BF", "#F87171"];

interface DashboardAnalyticsChartsProps {
  graphStatus?: GraphStatusResponse;
  graphView?: GraphViewResponse;
  graphLoading: boolean;
  graphError: boolean;
  onRetryGraph: () => void;
  agentRuns: AgentRunSummary[];
  agentRunsLoading: boolean;
  agentRunsError: boolean;
  onRetryAgentRuns: () => void;
  evaluationRuns: EvaluationHistoryItem[];
  evalLoading: boolean;
  evalError: boolean;
  onRetryEvaluation: () => void;
}

export function DashboardAnalyticsCharts({
  graphStatus,
  graphView,
  graphLoading,
  graphError,
  onRetryGraph,
  agentRuns,
  agentRunsLoading,
  agentRunsError,
  onRetryAgentRuns,
  evaluationRuns,
  evalLoading,
  evalError,
  onRetryEvaluation,
}: DashboardAnalyticsChartsProps) {
  const [topicView, setTopicView] = useState<"topics" | "entities">("topics");
  const [agentView, setAgentView] = useState<"gaps" | "compare">("gaps");
  const [evalView, setEvalView] = useState<"quality" | "latency">("quality");

  // 1. Research topics & entity distribution derived strictly from live Knowledge Graph nodes/edges
  const { topicChartData, entityCategoryData } = useMemo(() => {
    const countsByLabel = graphStatus?.node_counts_by_label ?? {};
    const entities = Object.entries(countsByLabel)
      .filter(([, count]) => count > 0)
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count);

    const nodes = graphView?.nodes ?? [];
    const edges = graphView?.edges ?? [];
    const edgeDegree = new Map<string, number>();
    for (const edge of edges) {
      edgeDegree.set(edge.source_id, (edgeDegree.get(edge.source_id) ?? 0) + 1);
      edgeDegree.set(edge.target_id, (edgeDegree.get(edge.target_id) ?? 0) + 1);
    }

    const topicNodes = nodes
      .filter((n) => n.label === "ResearchTopic")
      .map((node) => ({
        name: node.name.length > 20 ? `${node.name.slice(0, 19)}…` : node.name,
        connections: edgeDegree.get(node.node_id) ?? 1,
      }))
      .sort((a, b) => b.connections - a.connections)
      .slice(0, 7);

    return { topicChartData: topicNodes, entityCategoryData: entities };
  }, [graphStatus, graphView]);

  // 2. Research gap categories & paper comparison metrics from completed agent runs
  const { gapCategoryData, comparisonMetricsData, completedGapsCount, completedCompareCount } =
    useMemo(() => {
      const completedGaps = agentRuns.filter(
        (r) => r.routed_agent === "research_gaps" && r.status === "completed" && r.result_json
      );
      const completedCompares = agentRuns.filter(
        (r) => r.routed_agent === "compare" && r.status === "completed" && r.result_json
      );

      let explicitLimitations = 0;
      let underexplored = 0;
      let conflicting = 0;
      let concentrated = 0;
      let opportunities = 0;

      for (const run of completedGaps) {
        const parsed = run.result_json as unknown as Partial<ResearchGapResult>;
        explicitLimitations += parsed.explicit_limitations?.length ?? 0;
        opportunities += parsed.hypothetical_opportunities?.length ?? 0;
        for (const pat of parsed.observed_cross_paper_patterns ?? []) {
          if (pat.pattern_type === "underexplored_combination") underexplored += 1;
          else if (pat.pattern_type === "conflicting_finding") conflicting += 1;
          else concentrated += 1;
        }
      }

      const gapRows = [
        { category: "Explicit Limits", count: explicitLimitations },
        { category: "Underexplored", count: underexplored },
        { category: "Conflicting", count: conflicting },
        { category: "Method Focus", count: concentrated },
        { category: "Opportunities", count: opportunities },
      ].filter((row) => row.count > 0);

      const compareRows = completedCompares.slice(0, 6).map((run, idx) => {
        const parsed = run.result_json as unknown as Partial<PaperComparisonResult>;
        return {
          run: `Run #${completedCompares.length - idx}`,
          Papers: run.paper_ids_json?.length ?? parsed.papers?.length ?? 0,
          Dimensions: parsed.comparison_matrix?.length ?? 0,
        };
      });

      return {
        gapCategoryData: gapRows,
        comparisonMetricsData: compareRows,
        completedGapsCount: completedGaps.length,
        completedCompareCount: completedCompares.length,
      };
    }, [agentRuns]);

  // 3. RAG Evaluation & Retrieval performance from latest benchmark run
  const latestEval = evaluationRuns[0] ?? null;
  const { evalQualityData, evalLatencyData } = useMemo(() => {
    if (!latestEval) {
      return { evalQualityData: [], evalLatencyData: [] };
    }
    const quality = latestEval.results_json.map((r) => ({
      architecture: r.label,
      "Recall@K": +(r.retrieval.recall_at_k * 100).toFixed(1),
      MRR: +(r.retrieval.mrr * 100).toFixed(1),
      Citations: +(r.citation.citation_correctness * 100).toFixed(1),
      "Page Acc": +(r.citation.page_reference_accuracy * 100).toFixed(1),
    }));
    const latency = latestEval.results_json.map((r) => ({
      architecture: r.label,
      "Avg Retrieval": Math.round(r.retrieval.avg_retrieval_latency_ms),
      "P95 Retrieval": Math.round(r.retrieval.p95_retrieval_latency_ms),
      "Total Response": Math.round(r.avg_response_latency_ms),
    }));
    return { evalQualityData: quality, evalLatencyData: latency };
  }, [latestEval]);

  return (
    <div className="space-y-6">
      {/* Topics Distribution & Agent Analytics */}
      <div className="grid gap-6 lg:grid-cols-2">
        <GlassCard>
          <CardHeader className="flex flex-wrap items-start justify-between gap-3 sm:flex-row">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Network className="h-4 w-4 text-primary dark:text-[#A78BFA]" />
                Research Topics Distribution
              </CardTitle>
              <CardDescription>
                Derived from live Knowledge Graph nodes and paper connections
              </CardDescription>
            </div>
            <div className="flex items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
              <SimpleTooltip label="Topic nodes by graph degree">
                <button
                  type="button"
                  onClick={() => setTopicView("topics")}
                  className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                    topicView === "topics"
                      ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Topics
                </button>
              </SimpleTooltip>
              <SimpleTooltip label="All extracted entity categories">
                <button
                  type="button"
                  onClick={() => setTopicView("entities")}
                  className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                    topicView === "entities"
                      ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Entities
                </button>
              </SimpleTooltip>
            </div>
          </CardHeader>
          <CardContent className="h-72">
            {graphLoading ? (
              <LoadingSkeleton className="h-full w-full" />
            ) : graphError ? (
              <ErrorState
                title="Could not load Knowledge Graph metrics"
                description="Ensure backend graph service is reachable."
                onRetry={onRetryGraph}
              />
            ) : (topicView === "topics" ? topicChartData : entityCategoryData).length === 0 ? (
              <EmptyState
                title="No Knowledge Graph topics yet"
                description="Extract entities from processed papers in Knowledge Graph to inspect topic distribution."
                action={
                  <Button asChild size="sm" variant="outline">
                    <Link to="/graph">Open Knowledge Graph</Link>
                  </Button>
                }
              />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                {topicView === "topics" ? (
                  <BarChart data={topicChartData} layout="vertical" margin={{ left: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                    <XAxis type="number" allowDecimals={false} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <YAxis type="category" dataKey="name" width={115} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <Tooltip cursor={{ fill: "rgba(167, 139, 250, 0.08)" }} content={<ChartTooltip />} />
                    <Legend />
                    <Bar
                      dataKey="connections"
                      name="Graph Links"
                      radius={[0, 4, 4, 0]}
                      fill="#A78BFA"
                    >
                      {topicChartData.map((_, idx) => (
                        <Cell key={idx} fill={TOPIC_PALETTE[idx % TOPIC_PALETTE.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                ) : (
                  <BarChart data={entityCategoryData}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                    <XAxis dataKey="name" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <YAxis allowDecimals={false} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <Tooltip cursor={{ fill: "rgba(52, 211, 153, 0.08)" }} content={<ChartTooltip />} />
                    <Legend />
                    <Bar dataKey="count" name="Nodes" radius={[4, 4, 0, 0]} fill="#34D399">
                      {entityCategoryData.map((_, idx) => (
                        <Cell key={idx} fill={TOPIC_PALETTE[idx % TOPIC_PALETTE.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                )}
              </ResponsiveContainer>
            )}
          </CardContent>
        </GlassCard>

        <GlassCard>
          <CardHeader className="flex flex-wrap items-start justify-between gap-3 sm:flex-row">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                {agentView === "gaps" ? (
                  <FileSearch className="h-4 w-4 text-emerald-500 dark:text-[#34D399]" />
                ) : (
                  <GitCompareArrows className="h-4 w-4 text-primary dark:text-[#A78BFA]" />
                )}
                {agentView === "gaps" ? "Research Gap Categories" : "Paper Comparison Metrics"}
              </CardTitle>
              <CardDescription>
                {agentView === "gaps"
                  ? `Aggregated across ${completedGapsCount} completed gap analyses`
                  : `Dimensions & papers across ${completedCompareCount} completed comparisons`}
              </CardDescription>
            </div>
            <div className="flex items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
              <button
                type="button"
                onClick={() => setAgentView("gaps")}
                className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                  agentView === "gaps"
                    ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#34D399]"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Gaps
              </button>
              <button
                type="button"
                onClick={() => setAgentView("compare")}
                className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                  agentView === "compare"
                    ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Comparisons
              </button>
            </div>
          </CardHeader>
          <CardContent className="h-72">
            {agentRunsLoading ? (
              <LoadingSkeleton className="h-full w-full" />
            ) : agentRunsError ? (
              <ErrorState
                title="Could not load multi-agent runs"
                description="Verify backend agent history endpoint connectivity."
                onRetry={onRetryAgentRuns}
              />
            ) : (agentView === "gaps" ? gapCategoryData : comparisonMetricsData).length === 0 ? (
              <EmptyState
                title={
                  agentView === "gaps"
                    ? "No gap analyses recorded yet"
                    : "No paper comparisons recorded yet"
                }
                description={
                  agentView === "gaps"
                    ? "Run a Research Gap Analysis on 2+ processed papers to visualize gap categories."
                    : "Run Paper Comparison across 2+ papers to visualize matrix dimensions."
                }
                action={
                  <Button asChild size="sm" variant="outline">
                    <Link to={agentView === "gaps" ? "/gaps" : "/compare"}>
                      {agentView === "gaps" ? "Analyze Research Gaps" : "Compare Papers"}
                    </Link>
                  </Button>
                }
              />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                {agentView === "gaps" ? (
                  <BarChart data={gapCategoryData}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                    <XAxis dataKey="category" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <YAxis allowDecimals={false} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <Tooltip cursor={{ fill: "rgba(52, 211, 153, 0.08)" }} content={<ChartTooltip />} />
                    <Legend />
                    <Bar dataKey="count" name="Findings" radius={[4, 4, 0, 0]} fill="#34D399">
                      {gapCategoryData.map((_, idx) => (
                        <Cell key={idx} fill={TOPIC_PALETTE[(idx + 1) % TOPIC_PALETTE.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                ) : (
                  <BarChart data={comparisonMetricsData}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                    <XAxis dataKey="run" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <YAxis allowDecimals={false} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                    <Tooltip cursor={{ fill: "rgba(167, 139, 250, 0.08)" }} content={<ChartTooltip />} />
                    <Legend />
                    <Bar dataKey="Papers" fill="#A78BFA" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Dimensions" fill="#34D399" radius={[4, 4, 0, 0]} />
                  </BarChart>
                )}
              </ResponsiveContainer>
            )}
          </CardContent>
        </GlassCard>
      </div>

      {/* RAG Evaluation & Retrieval Performance */}
      <GlassCard>
        <CardHeader className="flex flex-wrap items-start justify-between gap-3 sm:flex-row">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Activity className="h-4 w-4 text-primary dark:text-[#A78BFA]" />
              RAG Evaluation & Retrieval Performance
            </CardTitle>
            <CardDescription>
              {latestEval
                ? `Latest run: ${latestEval.name} (${latestEval.total_cases} cases, Top-${latestEval.top_k})`
                : "Actual benchmark accuracy and retrieval latency across pipeline architectures"}
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {latestEval && <Badge variant="info">{latestEval.ragas_status}</Badge>}
            <div className="flex items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
              <button
                type="button"
                onClick={() => setEvalView("quality")}
                className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                  evalView === "quality"
                    ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                RAG Metrics (%)
              </button>
              <button
                type="button"
                onClick={() => setEvalView("latency")}
                className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                  evalView === "latency"
                    ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#34D399]"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Retrieval Latency (ms)
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="h-72">
          {evalLoading ? (
            <LoadingSkeleton className="h-full w-full" />
          ) : evalError ? (
            <ErrorState
              title="Could not load RAG evaluation benchmarks"
              description="Ensure the evaluation endpoint is accessible."
              onRetry={onRetryEvaluation}
            />
          ) : !latestEval || evalQualityData.length === 0 ? (
            <EmptyState
              title="No RAG evaluation runs executed yet"
              description="Run a benchmark in RAG Evaluation to visualize real Recall@K, MRR, citation accuracy, and latency."
              action={
                <Button asChild size="sm" variant="outline">
                  <Link to="/evaluation">Run Benchmark</Link>
                </Button>
              }
            />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              {evalView === "quality" ? (
                <BarChart data={evalQualityData}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                  <XAxis dataKey="architecture" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                  <YAxis domain={[0, 100]} className="text-xs" stroke="hsl(var(--muted-foreground))" />
                  <Tooltip cursor={{ fill: "rgba(167, 139, 250, 0.08)" }} content={<ChartTooltip unit="%" />} />
                  <Legend />
                  <Bar dataKey="Recall@K" fill="#60A5FA" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="MRR" fill="#34D399" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Citations" fill="#A78BFA" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Page Acc" fill="#FBBF24" radius={[4, 4, 0, 0]} />
                </BarChart>
              ) : (
                <BarChart data={evalLatencyData}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                  <XAxis dataKey="architecture" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                  <YAxis className="text-xs" stroke="hsl(var(--muted-foreground))" />
                  <Tooltip cursor={{ fill: "rgba(52, 211, 153, 0.08)" }} content={<ChartTooltip unit=" ms" />} />
                  <Legend />
                  <Bar dataKey="Avg Retrieval" fill="#A78BFA" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="P95 Retrieval" fill="#FBBF24" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Total Response" fill="#34D399" radius={[4, 4, 0, 0]} />
                </BarChart>
              )}
            </ResponsiveContainer>
          )}
        </CardContent>
      </GlassCard>
    </div>
  );
}
