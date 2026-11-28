import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  GitCompareArrows,
  History,
  LayoutGrid,
  Table2,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton, SecondaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type { AgentRunSummary, CitationItem, PaperComparisonResult } from "@/types/api";

function CellCitations({ citations }: { citations?: CitationItem[] }) {
  if (!citations || citations.length === 0) return null;
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {citations.slice(0, 3).map((cit) => (
        <Link
          key={`${cit.source_label}-${cit.chunk_id}`}
          to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
          title={`${cit.paper_title} — p. ${cit.page_number}: ${cit.snippet}`}
          className="inline-flex items-center gap-1 rounded border border-border bg-secondary/40 px-1.5 py-0.5 text-[10px] font-medium text-foreground transition-colors hover:border-primary hover:text-primary dark:border-[#292929] dark:bg-[#1C1C1C]"
        >
          <span>[{cit.source_label}]</span>
          <span className="text-muted-foreground">p.{cit.page_number}</span>
        </Link>
      ))}
    </div>
  );
}

export function ComparePage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [focusQuestion, setFocusQuestion] = useState("");
  const [result, setResult] = useState<PaperComparisonResult | null>(null);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [matrixLayout, setMatrixLayout] = useState<"papers_rows" | "dimensions_rows">(
    "papers_rows"
  );
  const [exportingFormat, setExportingFormat] = useState<"csv" | "pdf" | null>(null);

  const {
    data: papers = [],
    isLoading,
    isError: papersError,
    error: papersErrObj,
    refetch: refetchPapers,
  } = useQuery({
    queryKey: ["papers", "", "processed"],
    queryFn: () => apiClient.listPapers({ status: "processed" }),
    retry: 1,
  });

  const { data: pastRuns = [] } = useQuery({
    queryKey: ["agent-runs", "compare"],
    queryFn: () => apiClient.listAgentRuns("compare"),
    retry: 1,
  });

  const savedRuns = pastRuns.filter((run) => run.status === "completed" && run.result_json);

  const compareMutation = useMutation({
    mutationFn: () =>
      apiClient.comparePapers({
        paper_ids: selectedIds,
        focus_question: focusQuestion.trim() || undefined,
      }),
    onSuccess: (res) => {
      if (res.comparison_result) {
        setResult(res.comparison_result);
        setActiveRunId(res.run_id);
      }
      queryClient.invalidateQueries({ queryKey: ["agent-runs", "compare"] });
      toast({
        title: "Comparison generated",
        description: `Compared ${res.paper_ids.length} papers in ${res.latency_ms} ms.`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Comparison failed",
        description: err instanceof Error ? err.message : "Could not compare selected papers",
        variant: "error",
      });
    },
  });

  const handleLoadRun = (run: AgentRunSummary) => {
    if (!run.result_json) return;
    setResult(run.result_json as unknown as PaperComparisonResult);
    setActiveRunId(run.id);
    setSelectedIds(run.paper_ids_json ?? []);
  };

  const handleExport = async (format: "csv" | "pdf") => {
    if (!activeRunId) return;
    setExportingFormat(format);
    try {
      const blob = await apiClient.exportComparisonMatrix(activeRunId, format);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `researchiq-literature-matrix-${activeRunId}.${format}`;
      link.click();
      URL.revokeObjectURL(url);
      toast({
        title: `Matrix exported (${format.toUpperCase()})`,
        description: `Downloaded structured comparison with verified citations.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Export failed",
        description: err instanceof Error ? err.message : "Could not export matrix.",
        variant: "error",
      });
    } finally {
      setExportingFormat(null);
    }
  };

  const togglePaper = (paperId: number) => {
    setSelectedIds((prev) => {
      if (prev.includes(paperId)) return prev.filter((id) => id !== paperId);
      if (prev.length >= 10) return prev;
      return [...prev, paperId];
    });
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Multi-Paper Intelligence"
        title="Literature Review Matrix & Comparison"
        description="Compare objectives, methodologies, algorithms, datasets, metrics, results, and limitations with cell-level citations and CSV/PDF export."
      />

      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <GitCompareArrows className="h-4 w-4 text-primary" />
            Select 2–10 Papers to Compare
          </CardTitle>
          <CardDescription>
            LangGraph Paper Comparison Agent extracts objectives, methodologies, algorithms, datasets, metrics, results, and limitations.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {papersError ? (
            <ErrorState
              title="Unable to load papers"
              description={
                papersErrObj instanceof Error
                  ? papersErrObj.message
                  : "Check backend connectivity or sign in under Settings."
              }
              onRetry={() => refetchPapers()}
            />
          ) : isLoading ? (
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              <LoadingSkeleton className="h-16 w-full rounded-lg" />
              <LoadingSkeleton className="h-16 w-full rounded-lg" />
              <LoadingSkeleton className="h-16 w-full rounded-lg" />
            </div>
          ) : papers.length < 2 ? (
            <EmptyState
              title="At least 2 processed papers required"
              description="Upload and process at least two academic PDFs in My Papers before running a side-by-side comparison."
              action={
                <Button asChild variant="outline">
                  <Link to="/papers">Go to My Papers</Link>
                </Button>
              }
            />
          ) : (
            <>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {papers.map((paper) => (
                  <HoverCard
                    key={paper.id}
                    side="top"
                    triggerClassName="w-full"
                    content={
                      <div className="space-y-1">
                        <p className="font-semibold leading-snug">{paper.title}</p>
                        <p className="text-muted-foreground dark:text-[#A1A1AA]">
                          {paper.authors || paper.file_name}
                          {paper.publication_year ? ` • ${paper.publication_year}` : ""}
                        </p>
                        <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                          {paper.page_count ?? "—"} pages • {paper.indexed_chunks_count}/
                          {paper.chunk_count} indexed chunks
                        </p>
                      </div>
                    }
                  >
                    <label
                      className={`rq-zoom-card flex w-full cursor-pointer items-start gap-2.5 rounded-lg border p-3 text-xs ${
                        selectedIds.includes(paper.id)
                          ? "border-primary bg-primary/5 dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C]"
                          : "bg-card hover:bg-muted/40 dark:border-[#292929] dark:bg-[#151515] dark:hover:bg-[#1C1C1C]"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(paper.id)}
                        onChange={() => togglePaper(paper.id)}
                        className="mt-0.5 accent-primary"
                      />
                      <div className="min-w-0">
                        <p className="line-clamp-2 font-medium text-foreground">{paper.title}</p>
                        <p className="mt-0.5 truncate text-muted-foreground">
                          {paper.authors || paper.file_name}
                          {paper.publication_year ? ` • ${paper.publication_year}` : ""}
                        </p>
                      </div>
                    </label>
                  </HoverCard>
                ))}
              </div>

              <div className="flex flex-wrap gap-2">
                <Input
                  value={focusQuestion}
                  onChange={(e) => setFocusQuestion(e.target.value)}
                  placeholder="Optional focus (e.g., retrieval accuracy vs latency trade-offs)…"
                  className="min-w-[260px] flex-1"
                />
                <SimpleTooltip
                  label="Run Paper Comparison"
                  description="Compare 2–10 selected papers across objectives, methods, datasets, and limits"
                >
                  <PrimaryButton
                    disabled={
                      selectedIds.length < 2 ||
                      selectedIds.length > 10 ||
                      compareMutation.isPending
                    }
                    onClick={() => compareMutation.mutate()}
                  >
                    {compareMutation.isPending
                      ? "Comparing Papers…"
                      : `Compare (${selectedIds.length} selected)`}
                  </PrimaryButton>
                </SimpleTooltip>
              </div>
            </>
          )}

          {compareMutation.isError && (
            <ErrorState
              title="Comparison agent failed"
              description={
                compareMutation.error instanceof Error
                  ? compareMutation.error.message
                  : "Check backend logs and GEMINI_API_KEY configuration."
              }
            />
          )}
        </CardContent>
      </GlassCard>

      {savedRuns.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm">
              <History className="h-4 w-4 text-primary" />
              Saved Comparisons ({savedRuns.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {savedRuns.slice(0, 8).map((run) => (
              <SimpleTooltip
                key={run.id}
                label="Load saved comparison"
                description={`${run.paper_ids_json.length} papers • Created ${new Date(run.created_at).toLocaleString()}`}
              >
                <button
                  type="button"
                  onClick={() => handleLoadRun(run)}
                  className={`rq-zoom-btn rounded-lg border px-3 py-1.5 text-left text-xs ${
                    activeRunId === run.id
                      ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                      : "hover:bg-muted/40 dark:border-[#292929] dark:hover:bg-[#1C1C1C]"
                  }`}
                >
                  <span className="line-clamp-1 max-w-[260px] font-medium">{run.query}</span>
                  <span className="block text-[11px] text-muted-foreground">
                    {run.paper_ids_json.length} papers • {new Date(run.created_at).toLocaleDateString()}
                  </span>
                </button>
              </SimpleTooltip>
            ))}
          </CardContent>
        </Card>
      )}

      {result && (
        <>
          <GlassCard>
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="space-y-1">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Table2 className="h-4 w-4 text-primary" />
                  Structured Literature Review Matrix
                </CardTitle>
                <CardDescription>{result.cross_paper_synthesis}</CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-lg border border-border bg-secondary/40 p-0.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
                  <button
                    type="button"
                    onClick={() => setMatrixLayout("papers_rows")}
                    className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                      matrixLayout === "papers_rows"
                        ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    <Table2 className="h-3.5 w-3.5" />
                    Papers × Columns
                  </button>
                  <button
                    type="button"
                    onClick={() => setMatrixLayout("dimensions_rows")}
                    className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                      matrixLayout === "dimensions_rows"
                        ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    <LayoutGrid className="h-3.5 w-3.5" />
                    Dimensions × Papers
                  </button>
                </div>

                {activeRunId !== null && (
                  <>
                    <SimpleTooltip
                      label="Export Matrix as CSV"
                      description="Download all papers, extracted fields, and citations as a spreadsheet"
                    >
                      <SecondaryButton
                        size="sm"
                        disabled={exportingFormat !== null}
                        onClick={() => handleExport("csv")}
                      >
                        <FileSpreadsheet className="h-3.5 w-3.5" />
                        {exportingFormat === "csv" ? "Exporting…" : "Export CSV"}
                      </SecondaryButton>
                    </SimpleTooltip>
                    <SimpleTooltip
                      label="Export Matrix as PDF"
                      description="Download a formatted landscape PDF matrix with source citations"
                    >
                      <SecondaryButton
                        size="sm"
                        disabled={exportingFormat !== null}
                        onClick={() => handleExport("pdf")}
                      >
                        <FileText className="h-3.5 w-3.5" />
                        {exportingFormat === "pdf" ? "Generating PDF…" : "Export PDF"}
                        <Download className="h-3 w-3 opacity-70" />
                      </SecondaryButton>
                    </SimpleTooltip>
                  </>
                )}
              </div>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {matrixLayout === "papers_rows" ? (
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b uppercase text-muted-foreground dark:border-[#292929]">
                      <th className="min-w-[180px] pb-3 pr-4 font-medium">Paper</th>
                      <th className="min-w-[160px] pb-3 pr-4 font-medium">Objectives</th>
                      <th className="min-w-[170px] pb-3 pr-4 font-medium">Methodology</th>
                      <th className="min-w-[130px] pb-3 pr-4 font-medium">Algorithms</th>
                      <th className="min-w-[120px] pb-3 pr-4 font-medium">Datasets</th>
                      <th className="min-w-[120px] pb-3 pr-4 font-medium">Metrics</th>
                      <th className="min-w-[170px] pb-3 pr-4 font-medium">Results</th>
                      <th className="min-w-[170px] pb-3 pr-4 font-medium">Limitations</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y dark:divide-[#292929]">
                    {result.papers.map((entry) => (
                      <tr key={entry.paper_id} className="align-top">
                        <td className="py-3.5 pr-4">
                          <Link
                            to={`/papers/${entry.paper_id}`}
                            className="font-semibold text-foreground hover:text-primary"
                          >
                            {entry.paper_title}
                          </Link>
                          <p className="mt-0.5 text-[11px] text-muted-foreground">
                            {entry.authors || "Unknown"}
                            {entry.publication_year ? ` • ${entry.publication_year}` : ""}
                          </p>
                          <CellCitations citations={entry.citations} />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <p>{entry.objectives}</p>
                          <CellCitations citations={entry.dimension_citations?.["Objectives"]} />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <p>{entry.methodology}</p>
                          <CellCitations citations={entry.dimension_citations?.["Methodology"]} />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <div className="flex flex-wrap gap-1">
                            {entry.algorithms.length > 0
                              ? entry.algorithms.map((a) => (
                                  <Badge key={a} variant="secondary">
                                    {a}
                                  </Badge>
                                ))
                              : "Not reported"}
                          </div>
                          <CellCitations citations={entry.dimension_citations?.["Algorithms"]} />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <div className="flex flex-wrap gap-1">
                            {entry.datasets.length > 0
                              ? entry.datasets.map((d) => (
                                  <Badge key={d} variant="outline">
                                    {d}
                                  </Badge>
                                ))
                              : "Not reported"}
                          </div>
                          <CellCitations citations={entry.dimension_citations?.["Datasets"]} />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <p>{entry.evaluation_metrics.join(", ") || "Not reported"}</p>
                          <CellCitations
                            citations={entry.dimension_citations?.["Evaluation Metrics"]}
                          />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <p>{entry.results}</p>
                          <CellCitations citations={entry.dimension_citations?.["Results"]} />
                        </td>
                        <td className="py-3.5 pr-4 leading-relaxed text-muted-foreground">
                          <p>{entry.limitations}</p>
                          <CellCitations citations={entry.dimension_citations?.["Limitations"]} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-muted-foreground dark:border-[#292929]">
                      <th className="min-w-[160px] pb-3 pr-4 font-medium">Dimension</th>
                      {result.papers.map((p) => (
                        <th key={p.paper_id} className="min-w-[240px] pb-3 pr-4 font-medium">
                          <Link
                            to={`/papers/${p.paper_id}`}
                            className="text-foreground hover:text-primary"
                          >
                            {p.paper_title}
                          </Link>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y dark:divide-[#292929]">
                    {result.comparison_matrix.map((row) => (
                      <tr key={row.dimension} className="align-top">
                        <td className="py-3.5 pr-4 font-semibold">{row.dimension}</td>
                        {result.papers.map((p) => (
                          <td
                            key={`${row.dimension}-${p.paper_id}`}
                            className="py-3.5 pr-4 text-xs leading-relaxed text-muted-foreground"
                          >
                            <p>{row.values_by_paper[String(p.paper_id)] ?? "—"}</p>
                            <CellCitations
                              citations={row.citations_by_paper?.[String(p.paper_id)]}
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </GlassCard>

          {result.citations.length > 0 && (
            <GlassCard>
              <CardHeader className="pb-3">
                <CardTitle className="text-sm">Supporting Citations ({result.citations.length})</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {result.citations.map((cit) => (
                  <Link
                    key={`${cit.source_label}-${cit.chunk_id}`}
                    to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                    className="rq-zoom-btn inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-xs hover:border-primary hover:text-primary dark:border-[#292929] dark:bg-[#1C1C1C]"
                    title={cit.snippet}
                  >
                    <Badge variant="secondary">[{cit.source_label}]</Badge>
                    <span className="max-w-[200px] truncate">{cit.paper_title}</span>
                    <span className="text-muted-foreground">p. {cit.page_number}</span>
                    <ExternalLink className="h-3 w-3" />
                  </Link>
                ))}
              </CardContent>
            </GlassCard>
          )}
        </>
      )}
    </div>
  );
}
