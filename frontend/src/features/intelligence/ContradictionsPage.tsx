import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ExternalLink,
  History,
  Info,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type { ContradictionAnalysisResponse } from "@/types/api";

export function ContradictionsPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [focusTopic, setFocusTopic] = useState("");
  const [activeRun, setActiveRun] = useState<ContradictionAnalysisResponse | null>(null);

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

  const { data: savedRuns = [] } = useQuery({
    queryKey: ["intelligence-contradictions"],
    queryFn: apiClient.listContradictionAnalyses,
    retry: 1,
  });

  const displayedRun = activeRun ?? savedRuns[0] ?? null;

  const analyzeMutation = useMutation({
    mutationFn: () =>
      apiClient.analyzeContradictions({
        paper_ids: selectedIds.length >= 2 ? selectedIds : undefined,
        focus_topic: focusTopic.trim() || undefined,
      }),
    onSuccess: (res) => {
      setActiveRun(res);
      queryClient.invalidateQueries({ queryKey: ["intelligence-contradictions"] });
      toast({
        title: "Contradiction analysis complete",
        description: `Found ${res.true_contradictions_count} true contradiction(s) and ${res.conditional_differences_count} condition-explained variance(s).`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Contradiction analysis failed",
        description: err instanceof Error ? err.message : "Could not analyze contradictions.",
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

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Cross-Paper Validation"
        title="Contradiction & Condition Analyzer"
        description="Detect conflicting findings while comparing methodologies, datasets, and experimental conditions to prevent false contradiction alerts."
      />

      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Scale className="h-4 w-4 text-primary" />
            Compare 2–10 Papers for Experimental Conflicts
          </CardTitle>
          <CardDescription>
            Each conflict is cross-checked against datasets, model baselines, and experimental settings before flagging a genuine contradiction.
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
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              <LoadingSkeleton className="h-12 w-full rounded-lg" />
              <LoadingSkeleton className="h-12 w-full rounded-lg" />
            </div>
          ) : papers.length < 2 ? (
            <EmptyState
              title="At least 2 processed papers required"
              description="Upload and process at least two papers in My Papers to compare experimental findings and conditions."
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

              <div className="flex flex-wrap gap-2">
                <Input
                  value={focusTopic}
                  onChange={(e) => setFocusTopic(e.target.value)}
                  placeholder="Optional topic focus (e.g., reranker latency, chunk size sensitivity)…"
                  className="min-w-[240px] flex-1"
                />
                <SimpleTooltip
                  label="Detect Contradictions"
                  description="Compare claims and experimental settings across 2–10 papers"
                >
                  <PrimaryButton
                    disabled={papers.length < 2 || analyzeMutation.isPending}
                    onClick={() => analyzeMutation.mutate()}
                  >
                    {analyzeMutation.isPending
                      ? "Analyzing Conditions…"
                      : selectedIds.length >= 2
                        ? `Detect Conflicts (${selectedIds.length})`
                        : `Analyze Corpus (${Math.min(papers.length, 10)})`}
                  </PrimaryButton>
                </SimpleTooltip>
              </div>
            </>
          )}
        </CardContent>
      </GlassCard>

      {savedRuns.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm">
              <History className="h-4 w-4 text-primary" />
              Saved Contradiction Analyses ({savedRuns.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {savedRuns.slice(0, 8).map((run) => (
              <button
                key={run.id}
                type="button"
                onClick={() => setActiveRun(run)}
                className={`rq-zoom-btn rounded-lg border px-3 py-1.5 text-left text-xs ${
                  displayedRun?.id === run.id
                    ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                    : "hover:bg-muted/40 dark:border-[#292929] dark:hover:bg-[#1C1C1C]"
                }`}
              >
                <span className="block font-medium">
                  {run.focus_topic || `Corpus check (${run.paper_ids.length} papers)`}
                </span>
                <span className="text-[11px] text-muted-foreground">
                  {run.true_contradictions_count} contradictions •{" "}
                  {run.conditional_differences_count} explained variances
                </span>
              </button>
            ))}
          </CardContent>
        </Card>
      )}

      {displayedRun ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              label="True Contradictions"
              value={displayedRun.true_contradictions_count}
              icon={AlertTriangle}
              accent="amber"
              description="Conflicting results under comparable setups"
            />
            <StatCard
              label="Explained by Conditions"
              value={displayedRun.conditional_differences_count}
              icon={ShieldCheck}
              accent="emerald"
              description="Divergences attributable to dataset/setting differences"
            />
            <StatCard
              label="Verified Citations"
              value={displayedRun.citations.length}
              icon={Info}
              accent="blue"
              description="Page-grounded evidence passages linked below"
            />
          </div>

          <GlassCard>
            <CardHeader>
              <CardTitle className="text-base">Cross-Paper Finding Comparison</CardTitle>
              <CardDescription>{displayedRun.summary}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {displayedRun.findings.length === 0 ? (
                <EmptyState
                  title="No conflicting findings detected"
                  description="The selected papers did not show opposing experimental findings in the analyzed passages."
                />
              ) : (
                displayedRun.findings.map((finding, idx) => (
                  <div
                    key={`${finding.topic}-${idx}`}
                    className="rounded-xl border border-border bg-card/70 p-4 dark:border-[#292929] dark:bg-[#151515]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-foreground">{finding.topic}</h3>
                      <div className="flex flex-wrap items-center gap-2">
                        {finding.is_true_contradiction ? (
                          <Badge variant="destructive">True Contradiction</Badge>
                        ) : finding.finding_type === "methodological_difference" ? (
                          <Badge variant="secondary">Methodological Difference</Badge>
                        ) : (
                          <Badge variant="warning">Explained by Experimental Conditions</Badge>
                        )}
                        <Badge variant="outline">
                          {finding.experimental_conditions_match
                            ? "Matching Conditions"
                            : "Different Datasets / Settings"}
                        </Badge>
                      </div>
                    </div>

                    <div className="mt-3 grid gap-3 md:grid-cols-2">
                      <div className="rounded-lg border border-border bg-muted/20 p-3 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
                        <Link
                          to={`/papers/${finding.paper_a_id}`}
                          className="font-semibold text-primary hover:underline"
                        >
                          {finding.paper_a_title}
                        </Link>
                        <p className="mt-1.5 text-foreground">{finding.paper_a_claim}</p>
                        <p className="mt-1.5 text-[11px] text-muted-foreground">
                          <span className="font-semibold text-foreground">Conditions:</span>{" "}
                          {finding.paper_a_conditions}
                        </p>
                      </div>
                      <div className="rounded-lg border border-border bg-muted/20 p-3 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
                        <Link
                          to={`/papers/${finding.paper_b_id}`}
                          className="font-semibold text-primary hover:underline"
                        >
                          {finding.paper_b_title}
                        </Link>
                        <p className="mt-1.5 text-foreground">{finding.paper_b_claim}</p>
                        <p className="mt-1.5 text-[11px] text-muted-foreground">
                          <span className="font-semibold text-foreground">Conditions:</span>{" "}
                          {finding.paper_b_conditions}
                        </p>
                      </div>
                    </div>

                    <p className="mt-3 text-xs leading-relaxed text-muted-foreground dark:text-[#A1A1AA]">
                      <span className="font-semibold text-foreground">Condition assessment:</span>{" "}
                      {finding.explanation}
                    </p>

                    {finding.citations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {finding.citations.map((cit) => (
                          <Link
                            key={`${cit.source_label}-${cit.chunk_id}`}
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
                  </div>
                ))
              )}
            </CardContent>
          </GlassCard>
        </div>
      ) : null}
    </div>
  );
}
