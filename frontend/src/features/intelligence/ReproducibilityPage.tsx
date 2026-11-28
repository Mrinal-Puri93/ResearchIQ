import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Code2,
  Database,
  ExternalLink,
  Sliders,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { SectionHeader } from "@/components/ui/section-header";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";

export function ReproducibilityPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  const {
    data: papers = [],
    isLoading: papersLoading,
    isError: papersError,
    error: papersErrObj,
    refetch: refetchPapers,
  } = useQuery({
    queryKey: ["papers", "", "processed"],
    queryFn: () => apiClient.listPapers({ status: "processed" }),
    retry: 1,
  });

  const {
    data: reports = [],
    isLoading: reportsLoading,
    isError: reportsError,
    error: reportsErrObj,
    refetch: refetchReports,
  } = useQuery({
    queryKey: ["intelligence-reproducibility"],
    queryFn: () => apiClient.listReproducibilityReports(),
    retry: 1,
  });

  const analyzeMutation = useMutation({
    mutationFn: () =>
      apiClient.analyzeReproducibility({
        paper_ids: selectedIds.length > 0 ? selectedIds : undefined,
      }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["intelligence-reproducibility"] });
      toast({
        title: "Reproducibility audit complete",
        description: `Evaluated ${res.length} paper(s) for settings, hyperparameters, and code/dataset links.`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Reproducibility analysis failed",
        description: err instanceof Error ? err.message : "Could not analyze reproducibility.",
        variant: "error",
      });
    },
  });

  const togglePaper = (paperId: number) => {
    setSelectedIds((prev) =>
      prev.includes(paperId)
        ? prev.filter((id) => id !== paperId)
        : prev.length < 10
          ? [...prev, paperId]
          : prev
    );
  };

  const avgScore =
    reports.length > 0
      ? Math.round(reports.reduce((acc, r) => acc + r.reproducibility_score, 0) / reports.length)
      : 0;
  const highCount = reports.filter((r) => r.reproducibility_level === "high").length;
  const codeCount = reports.filter((r) => r.code_available).length;
  const missingTotal = reports.reduce((acc, r) => acc + r.missing_details.length, 0);

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Experimental Rigor"
        title="Reproducibility Analyzer"
        description="Extract datasets, model configurations, hyperparameters, metrics, code/dataset links, and missing experimental settings with grounded citations."
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Avg Reproducibility"
          value={`${avgScore}%`}
          icon={ClipboardCheck}
          accent="violet"
          description="Composite score across datasets, configs, parameters, and links"
        />
        <StatCard
          label="High Rigor Papers"
          value={highCount}
          icon={CheckCircle2}
          accent="emerald"
          description="Papers scoring ≥ 75% on reported experimental criteria"
        />
        <StatCard
          label="Code Referenced"
          value={codeCount}
          icon={Code2}
          accent="blue"
          description="Papers explicitly referencing code repositories or artifacts"
        />
        <StatCard
          label="Missing Detail Flags"
          value={missingTotal}
          icon={AlertTriangle}
          accent="amber"
          description="Unreported hyperparameters, hardware, or artifact links"
        />
      </div>

      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Sliders className="h-4 w-4 text-primary" />
            Select Papers to Audit Reproducibility
          </CardTitle>
          <CardDescription>
            Inspect 1–10 processed papers (or leave empty to analyze up to 10 recent processed papers).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {papersError ? (
            <ErrorState
              title="Unable to load processed papers"
              description={
                papersErrObj instanceof Error ? papersErrObj.message : "Check backend API."
              }
              onRetry={() => refetchPapers()}
            />
          ) : papersLoading ? (
            <LoadingSkeleton className="h-12 w-full rounded-lg" />
          ) : papers.length === 0 ? (
            <EmptyState
              title="No processed papers available"
              description="Upload and process PDFs in My Papers first."
              action={
                <Button asChild variant="outline">
                  <Link to="/papers">Go to My Papers</Link>
                </Button>
              }
            />
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {papers.map((paper) => (
                  <button
                    key={paper.id}
                    type="button"
                    onClick={() => togglePaper(paper.id)}
                    className={`rq-zoom-btn rounded-full border px-3 py-1 text-xs transition-colors ${
                      selectedIds.includes(paper.id)
                        ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                        : "text-muted-foreground hover:bg-muted/40 dark:border-[#292929] dark:hover:bg-[#1C1C1C]"
                    }`}
                  >
                    {paper.title}
                  </button>
                ))}
              </div>
              <SimpleTooltip
                label="Run Reproducibility Analyzer"
                description="Extract configurations, hyperparameters, code/dataset links, and missing settings"
              >
                <PrimaryButton
                  disabled={papers.length === 0 || analyzeMutation.isPending}
                  onClick={() => analyzeMutation.mutate()}
                >
                  {analyzeMutation.isPending
                    ? "Auditing Experimental Setup…"
                    : selectedIds.length > 0
                      ? `Analyze Reproducibility (${selectedIds.length})`
                      : `Analyze Corpus (${Math.min(papers.length, 10)})`}
                </PrimaryButton>
              </SimpleTooltip>
            </>
          )}
        </CardContent>
      </GlassCard>

      {reportsError ? (
        <ErrorState
          title="Could not load reproducibility reports"
          description={reportsErrObj instanceof Error ? reportsErrObj.message : "Backend error."}
          onRetry={() => refetchReports()}
        />
      ) : reportsLoading ? (
        <LoadingSkeleton className="h-44 w-full rounded-xl" />
      ) : reports.length === 0 ? (
        <EmptyState
          title="No reproducibility audits run yet"
          description="Run the Reproducibility Analyzer above to extract experimental setups and highlight missing details."
        />
      ) : (
        <div className="space-y-4">
          {reports.map((rep) => (
            <GlassCard key={rep.id}>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <Link
                      to={`/papers/${rep.paper_id}`}
                      className="text-base font-semibold text-foreground hover:text-primary"
                    >
                      {rep.paper_title}
                    </Link>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {rep.authors || "Unknown"}
                      {rep.publication_year ? ` • ${rep.publication_year}` : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      variant={
                        rep.reproducibility_level === "high"
                          ? "success"
                          : rep.reproducibility_level === "moderate"
                            ? "warning"
                            : "destructive"
                      }
                      className="tabular-nums"
                    >
                      {Math.round(rep.reproducibility_score)}% • {rep.reproducibility_level} rigor
                    </Badge>
                    <Badge variant={rep.code_available ? "success" : "outline"} className="gap-1">
                      <Code2 className="h-3 w-3" />
                      {rep.code_available ? "Code Referenced" : "No Code Link"}
                    </Badge>
                    <Badge
                      variant={rep.dataset_links_referenced ? "success" : "outline"}
                      className="gap-1"
                    >
                      <Database className="h-3 w-3" />
                      {rep.dataset_links_referenced ? "Dataset Linked" : "No Dataset Link"}
                    </Badge>
                  </div>
                </div>
                <CardDescription className="pt-1">{rep.summary}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {(rep.code_reference || rep.dataset_reference) && (
                  <div className="grid gap-3 md:grid-cols-2">
                    {rep.code_reference && (
                      <div className="rounded-lg border border-border bg-muted/20 p-2.5 dark:border-[#292929] dark:bg-[#1C1C1C]">
                        <span className="font-semibold text-foreground">Code Reference: </span>
                        <span className="text-muted-foreground">{rep.code_reference}</span>
                      </div>
                    )}
                    {rep.dataset_reference && (
                      <div className="rounded-lg border border-border bg-muted/20 p-2.5 dark:border-[#292929] dark:bg-[#1C1C1C]">
                        <span className="font-semibold text-foreground">Dataset Reference: </span>
                        <span className="text-muted-foreground">{rep.dataset_reference}</span>
                      </div>
                    )}
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <p className="mb-1 font-semibold text-foreground">Datasets</p>
                    <div className="flex flex-wrap gap-1">
                      {rep.datasets.length > 0 ? (
                        rep.datasets.map((d) => (
                          <Badge key={d} variant="outline">
                            {d}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">None reported</span>
                      )}
                    </div>
                  </div>
                  <div>
                    <p className="mb-1 font-semibold text-foreground">Model Configurations</p>
                    <div className="flex flex-wrap gap-1">
                      {rep.model_configs.length > 0 ? (
                        rep.model_configs.map((m) => (
                          <Badge key={m} variant="secondary">
                            {m}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">None reported</span>
                      )}
                    </div>
                  </div>
                  <div>
                    <p className="mb-1 font-semibold text-foreground">Hyperparameters</p>
                    <div className="flex flex-wrap gap-1">
                      {rep.hyperparameters.length > 0 ? (
                        rep.hyperparameters.map((h) => (
                          <Badge key={h} variant="secondary">
                            {h}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">None reported</span>
                      )}
                    </div>
                  </div>
                  <div>
                    <p className="mb-1 font-semibold text-foreground">Metrics</p>
                    <div className="flex flex-wrap gap-1">
                      {rep.metrics.length > 0 ? (
                        rep.metrics.map((m) => (
                          <Badge key={m} variant="outline">
                            {m}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">None reported</span>
                      )}
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <p className="mb-1 font-semibold text-foreground">Experimental Settings</p>
                    <div className="flex flex-wrap gap-1">
                      {rep.experimental_settings.length > 0 ? (
                        rep.experimental_settings.map((s) => (
                          <Badge key={s} variant="secondary">
                            {s}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">None reported</span>
                      )}
                    </div>
                  </div>
                </div>

                {rep.missing_details.length > 0 && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                    <p className="mb-1.5 font-semibold text-amber-400">
                      Missing Experimental Details ({rep.missing_details.length})
                    </p>
                    <ul className="list-disc space-y-1 pl-4 text-muted-foreground">
                      {rep.missing_details.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {rep.citations.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {rep.citations.map((cit) => (
                      <Link
                        key={`${rep.id}-${cit.source_label}-${cit.chunk_id}`}
                        to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                        title={cit.snippet}
                        className="rq-zoom-btn inline-flex items-center gap-1 rounded-full border border-border bg-card px-2.5 py-0.5 text-[11px] hover:border-primary hover:text-primary dark:border-[#292929] dark:bg-[#1C1C1C]"
                      >
                        <Badge variant="secondary">[{cit.source_label}]</Badge>
                        <span className="max-w-[160px] truncate">{cit.paper_title}</span>
                        <span className="text-muted-foreground">p.{cit.page_number}</span>
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    ))}
                  </div>
                )}
              </CardContent>
            </GlassCard>
          ))}
        </div>
      )}
    </div>
  );
}
