import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Database,
  FileSearch,
  FileText,
  GitCompareArrows,
  Layers,
  Network,
  Sparkles,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton, SecondaryButton } from "@/components/ui/button";
import {
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ChartTooltip } from "@/components/ui/chart-tooltip";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { SectionHeader } from "@/components/ui/section-header";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { DashboardAnalyticsCharts } from "@/features/dashboard/DashboardAnalyticsCharts";
import { apiClient } from "@/services/apiClient";

export function DashboardPage() {
  const [activityChartMode, setActivityChartMode] = useState<"trends" | "uploads">("trends");
  const [showQueriesSeries, setShowQueriesSeries] = useState(true);
  const [showUploadsSeries, setShowUploadsSeries] = useState(true);

  const {
    data: summary,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: apiClient.getDashboardSummary,
    retry: 1,
  });

  const {
    data: graphStatus,
    isLoading: graphStatusLoading,
    isError: graphStatusError,
    refetch: refetchGraphStatus,
  } = useQuery({
    queryKey: ["graph-status"],
    queryFn: apiClient.getGraphStatus,
    retry: 1,
  });

  const {
    data: graphView,
    isLoading: graphViewLoading,
    isError: graphViewError,
    refetch: refetchGraphView,
  } = useQuery({
    queryKey: ["graph-explore", "dashboard"],
    queryFn: () => apiClient.exploreGraph(),
    retry: 1,
  });

  const {
    data: agentRuns = [],
    isLoading: agentRunsLoading,
    isError: agentRunsError,
    refetch: refetchAgentRuns,
  } = useQuery({
    queryKey: ["agent-runs", "all"],
    queryFn: () => apiClient.listAgentRuns(),
    retry: 1,
  });

  const {
    data: evaluationRuns = [],
    isLoading: evalLoading,
    isError: evalError,
    refetch: refetchEvaluation,
  } = useQuery({
    queryKey: ["evaluation-runs"],
    queryFn: apiClient.listEvaluationRuns,
    retry: 1,
  });

  const totalPapers = summary?.total_papers ?? 0;
  const processedPapers = summary?.processed_papers ?? 0;
  const pendingPapers = summary?.pending_papers ?? 0;
  const indexedPapers = summary?.indexed_papers ?? 0;
  const indexedChunks = summary?.indexed_chunks ?? 0;
  const totalQueries = summary?.total_queries ?? 0;
  const totalAgentRuns = summary?.total_agent_runs ?? 0;
  const activitySeries = summary?.activity_series ?? [];
  const processedPct = totalPapers > 0 ? Math.round((processedPapers / totalPapers) * 100) : 0;
  const indexedPct = totalPapers > 0 ? Math.round((indexedPapers / totalPapers) * 100) : 0;

  const researchTopicsCount =
    graphStatus?.node_counts_by_label?.ResearchTopic ??
    (graphView?.nodes.filter((n) => n.label === "ResearchTopic").length ?? 0);

  const uploadTimelineData = useMemo(() => {
    let runningTotal = 0;
    return activitySeries.map((point) => {
      runningTotal += point.uploads;
      return {
        ...point,
        cumulativeUploads: runningTotal,
      };
    });
  }, [activitySeries]);

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Workspace Overview"
        title="Research Intelligence Dashboard"
        description="Real-time corpus coverage, knowledge graph topics, agent insights, and retrieval analytics."
      />

      {isError && (
        <ErrorState
          title="Backend API unreachable"
          description={
            error instanceof Error
              ? `${error.message}. Start FastAPI on port 8000 to view live workspace metrics.`
              : "Could not reach the ResearchIQ API."
          }
          onRetry={() => refetch()}
        />
      )}

      {/* Live 5-Metric KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        <StatCard
          label="Total Papers Uploaded"
          value={totalPapers}
          icon={FileText}
          accent="violet"
          loading={isLoading}
          badge={<Badge variant="outline">{pendingPapers} pending</Badge>}
          progress={processedPct}
          description={`${processedPapers} processed manuscripts`}
          hoverContent={
            <div className="space-y-1.5">
              <p className="font-semibold">Total Papers Uploaded</p>
              <p className="text-muted-foreground dark:text-[#A1A1AA]">
                All PDFs stored in PostgreSQL ({processedPapers} processed, {pendingPapers} pending).
              </p>
            </div>
          }
        />

        <StatCard
          label="Indexed Papers"
          value={indexedPapers}
          icon={Database}
          accent="emerald"
          loading={isLoading}
          badge={<Badge variant="success">{indexedChunks} chunks</Badge>}
          progress={indexedPct}
          description={`${indexedPct}% embedded in Qdrant`}
          hoverContent={
            <div className="space-y-1.5">
              <p className="font-semibold">Vector Indexed Papers</p>
              <p className="text-muted-foreground dark:text-[#A1A1AA]">
                {indexedPapers} of {totalPapers} papers ({indexedChunks} chunks) indexed with BGE
                vectors in Qdrant.
              </p>
            </div>
          }
        />

        <StatCard
          label="Research Topics"
          value={researchTopicsCount}
          icon={Network}
          accent="blue"
          loading={graphStatusLoading && graphViewLoading}
          badge={
            <Badge variant="info">{graphStatus?.total_nodes ?? 0} nodes</Badge>
          }
          description={`${graphStatus?.total_edges ?? 0} graph relationships`}
          hoverContent={
            <div className="space-y-1.5">
              <p className="font-semibold">Knowledge Graph Topics</p>
              <p className="text-muted-foreground dark:text-[#A1A1AA]">
                {researchTopicsCount} distinct ResearchTopic nodes extracted across{" "}
                {graphStatus?.total_edges ?? 0} graph edges.
              </p>
            </div>
          }
        />

        <StatCard
          label="Research Activity"
          value={totalQueries + totalAgentRuns}
          icon={Activity}
          accent="violet"
          loading={isLoading}
          badge={
            <Badge variant="outline">{totalAgentRuns} agent runs</Badge>
          }
          description={`${totalQueries} RAG queries • ${totalAgentRuns} workflows`}
          hoverContent={
            <div className="space-y-1.5">
              <p className="font-semibold">Workspace Research Activity</p>
              <p className="text-muted-foreground dark:text-[#A1A1AA]">
                Combined {totalQueries} hybrid RAG inquiries and {totalAgentRuns} multi-agent
                comparison, review, and gap runs.
              </p>
            </div>
          }
        />

        <StatCard
          label="Processing Status"
          value={`${processedPct}%`}
          icon={Layers}
          accent="amber"
          loading={isLoading}
          hoverAlign="end"
          badge={
            <Badge variant={pendingPapers === 0 ? "success" : "warning"}>
              {pendingPapers === 0 ? "Up to date" : `${pendingPapers} queued`}
            </Badge>
          }
          progress={processedPct}
          description={`${processedPapers}/${totalPapers} ready • ${
            summary?.database_connected ? "DB Connected" : "DB Pending"
          }`}
          hoverContent={
            <div className="space-y-1.5">
              <p className="font-semibold">Pipeline Processing Status</p>
              <p className="text-muted-foreground dark:text-[#A1A1AA]">
                Tracks PDF extraction completion ({processedPapers}/{totalPapers}) and PostgreSQL
                database readiness.
              </p>
            </div>
          }
        />
      </div>

      {/* Research Activity Trends, Uploads Over Time & Quick Actions */}
      <div className="grid gap-6 lg:grid-cols-3">
        <GlassCard className="lg:col-span-2">
          <CardHeader className="flex flex-wrap items-start justify-between gap-3 sm:flex-row">
            <div>
              <CardTitle className="text-base">
                {activityChartMode === "trends"
                  ? "Research Activity Trends (Last 7 Days)"
                  : "Papers Uploaded Over Time (Last 7 Days)"}
              </CardTitle>
              <CardDescription>
                {activityChartMode === "trends"
                  ? "Daily RAG queries and manuscript uploads recorded in PostgreSQL"
                  : "Daily upload volume paired with cumulative 7-day uploads"}
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
                <button
                  type="button"
                  onClick={() => setActivityChartMode("trends")}
                  className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                    activityChartMode === "trends"
                      ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Activity Trends
                </button>
                <button
                  type="button"
                  onClick={() => setActivityChartMode("uploads")}
                  className={`rq-zoom-btn rounded-md px-2.5 py-1 font-medium transition-colors ${
                    activityChartMode === "uploads"
                      ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#34D399]"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Uploads Over Time
                </button>
              </div>
              <Badge variant={summary?.database_connected ? "success" : "warning"}>
                {summary?.database_connected ? "Live DB" : "DB Offline"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="h-72">
            {isLoading ? (
              <LoadingSkeleton className="h-full w-full" />
            ) : isError ? (
              <ErrorState
                title="Activity telemetry unavailable"
                description="Reconnect to the FastAPI backend to load recent activity."
                onRetry={() => refetch()}
              />
            ) : activitySeries.length === 0 ? (
              <EmptyState
                title="No 7-day activity recorded yet"
                description="Upload a paper or run a RAG query to populate your timeline."
              />
            ) : activityChartMode === "trends" ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={activitySeries}>
                  <defs>
                    <linearGradient id="queriesFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#A78BFA" stopOpacity={0.24} />
                      <stop offset="95%" stopColor="#A78BFA" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="uploadsFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#34D399" stopOpacity={0.22} />
                      <stop offset="95%" stopColor="#34D399" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                  <XAxis dataKey="day" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                  <YAxis
                    allowDecimals={false}
                    className="text-xs"
                    stroke="hsl(var(--muted-foreground))"
                  />
                  <Tooltip
                    cursor={{ stroke: "hsl(var(--border))", strokeWidth: 1 }}
                    content={<ChartTooltip />}
                  />
                  <Legend
                    onClick={(entry) => {
                      if (entry.dataKey === "queries") setShowQueriesSeries((v) => !v);
                      if (entry.dataKey === "uploads") setShowUploadsSeries((v) => !v);
                    }}
                    wrapperStyle={{ cursor: "pointer", fontSize: "12px" }}
                  />
                  {showQueriesSeries && (
                    <Area
                      type="monotone"
                      dataKey="queries"
                      name="RAG Queries"
                      stroke="#A78BFA"
                      fill="url(#queriesFill)"
                      strokeWidth={2}
                      activeDot={{ r: 6, strokeWidth: 2, stroke: "hsl(var(--background))", fill: "#A78BFA" }}
                    />
                  )}
                  {showUploadsSeries && (
                    <Area
                      type="monotone"
                      dataKey="uploads"
                      name="Paper Uploads"
                      stroke="#34D399"
                      fill="url(#uploadsFill)"
                      strokeWidth={2}
                      activeDot={{ r: 6, strokeWidth: 2, stroke: "hsl(var(--background))", fill: "#34D399" }}
                    />
                  )}
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={uploadTimelineData}>
                  <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.35} className="stroke-border" />
                  <XAxis dataKey="day" className="text-xs" stroke="hsl(var(--muted-foreground))" />
                  <YAxis
                    allowDecimals={false}
                    className="text-xs"
                    stroke="hsl(var(--muted-foreground))"
                  />
                  <Tooltip
                    cursor={{ fill: "rgba(52, 211, 153, 0.08)" }}
                    content={<ChartTooltip />}
                  />
                  <Legend />
                  <Bar
                    dataKey="uploads"
                    name="Daily Uploads"
                    fill="#34D399"
                    radius={[4, 4, 0, 0]}
                    barSize={26}
                  />
                  <Line
                    type="monotone"
                    dataKey="cumulativeUploads"
                    name="7-Day Cumulative"
                    stroke="#A78BFA"
                    strokeWidth={2.2}
                    dot={{ r: 3.5, fill: "#A78BFA" }}
                    activeDot={{ r: 6, fill: "#A78BFA" }}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </GlassCard>

        <GlassCard>
          <CardHeader>
            <CardTitle className="text-base">Quick Actions</CardTitle>
            <CardDescription>Launch core intelligence workflows</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-2.5">
            <SimpleTooltip label="Go to My Papers" description="Upload a PDF and extract section chunks" side="left">
              <PrimaryButton asChild className="justify-between">
                <Link to="/papers">
                  <span className="flex items-center gap-2">
                    <Upload className="h-4 w-4" />
                    Upload Research PDF
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </PrimaryButton>
            </SimpleTooltip>
            <SimpleTooltip label="Open AI Research Assistant" description="Query indexed papers with page citations" side="left">
              <SecondaryButton asChild className="justify-between">
                <Link to="/assistant">
                  <span className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4" />
                    Ask AI Research Assistant
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </SecondaryButton>
            </SimpleTooltip>
            <SimpleTooltip label="Compare Multiple Papers" description="Generate structured multi-paper comparisons" side="left">
              <Button asChild variant="outline" className="justify-between">
                <Link to="/compare">
                  <span className="flex items-center gap-2">
                    <GitCompareArrows className="h-4 w-4" />
                    Compare Multiple Papers
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </SimpleTooltip>
            <SimpleTooltip label="Analyze Research Gaps" description="Identify methodology limits and open questions" side="left">
              <Button asChild variant="outline" className="justify-between">
                <Link to="/gaps">
                  <span className="flex items-center gap-2">
                    <FileSearch className="h-4 w-4" />
                    Analyze Research Gaps
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </SimpleTooltip>
            <SimpleTooltip label="Explore Knowledge Graph" description="Inspect extracted entities and cross-paper links" side="left">
              <Button asChild variant="outline" className="justify-between">
                <Link to="/graph">
                  <span className="flex items-center gap-2">
                    <Network className="h-4 w-4" />
                    Explore Knowledge Graph
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </SimpleTooltip>
            <SimpleTooltip label="Run RAGAS Benchmarks" description="Evaluate faithfulness, MRR, and citation accuracy" side="left">
              <Button asChild variant="ghost" className="justify-between">
                <Link to="/evaluation">
                  <span className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4" />
                    Run RAGAS Benchmarks
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </SimpleTooltip>
          </CardContent>
        </GlassCard>
      </div>

      {/* Knowledge Graph Topics, Multi-Agent Insights & RAG Evaluation Charts */}
      <DashboardAnalyticsCharts
        graphStatus={graphStatus}
        graphView={graphView}
        graphLoading={graphStatusLoading || graphViewLoading}
        graphError={graphStatusError || graphViewError}
        onRetryGraph={() => {
          refetchGraphStatus();
          refetchGraphView();
        }}
        agentRuns={agentRuns}
        agentRunsLoading={agentRunsLoading}
        agentRunsError={agentRunsError}
        onRetryAgentRuns={() => refetchAgentRuns()}
        evaluationRuns={evaluationRuns}
        evalLoading={evalLoading}
        evalError={evalError}
        onRetryEvaluation={() => refetchEvaluation()}
      />

      {/* Live Recent Uploads & Recent Queries */}
      <div className="grid gap-6 lg:grid-cols-2">
        <GlassCard>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base">Recent Uploads</CardTitle>
              <CardDescription>Latest manuscripts in your Research Library</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link to="/papers">View all</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {isLoading ? (
              <LoadingSkeleton className="h-28 w-full" />
            ) : !summary || summary.recent_uploads.length === 0 ? (
              <EmptyState
                title="No papers uploaded yet"
                description="Upload an academic PDF in Research Library to populate your workspace."
                action={
                  <Button asChild size="sm">
                    <Link to="/papers">Upload PDF</Link>
                  </Button>
                }
              />
            ) : (
              summary.recent_uploads.map((paper) => (
                <HoverCard
                  key={paper.id}
                  side="top"
                  triggerClassName="w-full"
                  content={
                    <div className="space-y-1.5">
                      <p className="font-semibold leading-snug">{paper.title}</p>
                      <p className="text-muted-foreground dark:text-[#A1A1AA]">
                        {paper.authors || "Authors not detected"}
                      </p>
                      <div className="flex flex-wrap gap-1.5 pt-1 text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                        <span>{paper.page_count ?? "—"} pages</span>
                        <span>•</span>
                        <span>Ingestion: {paper.status}</span>
                        <span>•</span>
                        <span>Vectors: {paper.embedding_status}</span>
                      </div>
                    </div>
                  }
                >
                  <Link
                    to={`/papers/${paper.id}`}
                    className="rq-zoom-card flex w-full items-start justify-between gap-3 rounded-lg border bg-card p-3 hover:bg-muted/40 dark:border-[#292929] dark:bg-[#1C1C1C]/70 dark:hover:bg-[#1C1C1C]"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{paper.title}</p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {paper.authors ? `${paper.authors} • ` : ""}
                        {paper.page_count ?? "—"} pages •{" "}
                        {new Date(paper.created_at).toLocaleDateString()}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <Badge variant={paper.status === "processed" ? "success" : "warning"}>
                        {paper.status}
                      </Badge>
                      <Badge
                        variant={paper.embedding_status === "indexed" ? "success" : "secondary"}
                      >
                        {paper.embedding_status}
                      </Badge>
                    </div>
                  </Link>
                </HoverCard>
              ))
            )}
          </CardContent>
        </GlassCard>

        <GlassCard>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base">Recent Research Queries</CardTitle>
              <CardDescription>Latest RAG inquiries & measured latencies</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm">
              <Link to="/assistant">Open Assistant</Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {isLoading ? (
              <LoadingSkeleton className="h-28 w-full" />
            ) : !summary || summary.recent_queries.length === 0 ? (
              <EmptyState
                title="No research queries yet"
                description="Ask a grounded question in the AI Research Assistant to start tracking query history."
                action={
                  <Button asChild size="sm" variant="outline">
                    <Link to="/assistant">Open AI Assistant</Link>
                  </Button>
                }
              />
            ) : (
              summary.recent_queries.map((item) => (
                <HoverCard
                  key={item.id}
                  side="top"
                  triggerClassName="w-full"
                  content={
                    <div className="space-y-1.5">
                      <p className="font-semibold leading-snug">{item.query_text}</p>
                      <p className="text-muted-foreground dark:text-[#A1A1AA]">
                        Mode: {item.mode.toUpperCase()}
                        {item.latency_ms !== null ? ` • Latency: ${item.latency_ms} ms` : ""}
                      </p>
                      <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                        Open AI Research Assistant to inspect cited passages.
                      </p>
                    </div>
                  }
                >
                  <Link
                    to="/assistant"
                    className="rq-zoom-card block w-full rounded-lg border bg-card p-3 hover:bg-muted/40 dark:border-[#292929] dark:bg-[#1C1C1C]/70 dark:hover:bg-[#1C1C1C]"
                  >
                    <p className="text-sm font-medium leading-snug">{item.query_text}</p>
                    <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                      <div className="flex items-center gap-2">
                        <Badge variant="secondary">{item.mode.toUpperCase()}</Badge>
                        {item.latency_ms !== null && <span>{item.latency_ms} ms</span>}
                      </div>
                      <span>{new Date(item.created_at).toLocaleString()}</span>
                    </div>
                  </Link>
                </HoverCard>
              ))
            )}
          </CardContent>
        </GlassCard>
      </div>
    </div>
  );
}
