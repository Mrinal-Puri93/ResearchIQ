import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ExternalLink,
  FileSearch,
  History,
  Lightbulb,
  ShieldAlert,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { PrimaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type { AgentRunSummary, ResearchGapResult } from "@/types/api";

export function GapsPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [focusTopic, setFocusTopic] = useState("");
  const [result, setResult] = useState<ResearchGapResult | null>(null);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);

  const {
    data: papers = [],
    isError: papersError,
    error: papersErrObj,
    refetch: refetchPapers,
  } = useQuery({
    queryKey: ["papers", "", "processed"],
    queryFn: () => apiClient.listPapers({ status: "processed" }),
    retry: 1,
  });

  const { data: pastRuns = [] } = useQuery({
    queryKey: ["agent-runs", "research_gaps"],
    queryFn: () => apiClient.listAgentRuns("research_gaps"),
    retry: 1,
  });

  const savedRuns = pastRuns.filter((run) => run.status === "completed" && run.result_json);

  const gapsMutation = useMutation({
    mutationFn: () =>
      apiClient.analyzeResearchGaps({
        paper_ids: selectedIds.length >= 2 ? selectedIds : undefined,
        focus_topic: focusTopic.trim() || undefined,
      }),
    onSuccess: (res) => {
      if (res.research_gap_result) {
        setResult(res.research_gap_result);
        setActiveRunId(res.run_id);
      }
      queryClient.invalidateQueries({ queryKey: ["agent-runs", "research_gaps"] });
      toast({
        title: "Research gap analysis complete",
        description: `Analyzed ${res.paper_ids.length} papers in ${res.latency_ms} ms.`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Gap analysis failed",
        description: err instanceof Error ? err.message : "Could not analyze research gaps",
        variant: "error",
      });
    },
  });

  const handleLoadRun = (run: AgentRunSummary) => {
    if (!run.result_json) return;
    setResult(run.result_json as unknown as ResearchGapResult);
    setActiveRunId(run.id);
    setSelectedIds(run.paper_ids_json ?? []);
  };

  const togglePaper = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : prev.length < 10 ? [...prev, id] : prev
    );
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Evidence-Grounded Discovery"
        title="Research Gap Analysis"
        description="Distinguish explicit author limitations from cross-paper patterns and candidate directions."
      />

      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FileSearch className="h-4 w-4 text-primary" />
            Corpus-Scoped Research Gap Analysis
          </CardTitle>
          <CardDescription>
            Strictly separates author-stated limitations, observed cross-paper patterns, and hypothetical opportunities without claiming global novelty.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {papersError && (
            <ErrorState
              title="Unable to load papers"
              description={
                papersErrObj instanceof Error
                  ? papersErrObj.message
                  : "Check backend connectivity or sign in under Settings."
              }
              onRetry={() => refetchPapers()}
            />
          )}
          {papers.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {papers.map((paper) => (
                <HoverCard
                  key={paper.id}
                  side="top"
                  content={
                    <div className="space-y-1">
                      <p className="font-semibold leading-snug">{paper.title}</p>
                      <p className="text-muted-foreground dark:text-[#A1A1AA]">
                        {paper.authors || paper.file_name}
                        {paper.publication_year ? ` • ${paper.publication_year}` : ""}
                      </p>
                      <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                        Click to include or exclude from gap scope
                      </p>
                    </div>
                  }
                >
                  <button
                    type="button"
                    onClick={() => togglePaper(paper.id)}
                    className={`rq-zoom-btn rounded-full border px-3 py-1 text-xs ${
                      selectedIds.includes(paper.id)
                        ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                        : "text-muted-foreground hover:bg-muted/40 dark:border-[#292929] dark:hover:bg-[#1C1C1C]"
                    }`}
                  >
                    {paper.title}
                  </button>
                </HoverCard>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <Input
              value={focusTopic}
              onChange={(e) => setFocusTopic(e.target.value)}
              placeholder="Optional focus area (e.g., evaluation benchmarks, latency, clinical generalization)…"
              className="min-w-[260px] flex-1"
            />
            <SimpleTooltip
              label="Analyze Research Gaps"
              description="Extract author limitations, cross-paper patterns, and future opportunities"
            >
              <PrimaryButton
                disabled={papers.length < 2 || gapsMutation.isPending}
                onClick={() => gapsMutation.mutate()}
              >
                {gapsMutation.isPending
                  ? "Analyzing Gaps…"
                  : selectedIds.length >= 2
                  ? `Analyze Selected (${selectedIds.length})`
                  : `Analyze All Processed (${Math.min(papers.length, 10)})`}
              </PrimaryButton>
            </SimpleTooltip>
          </div>

          {gapsMutation.isError && (
            <ErrorState
              title="Research gap agent failed"
              description={
                gapsMutation.error instanceof Error
                  ? gapsMutation.error.message
                  : "Ensure at least 2 papers are processed and GEMINI_API_KEY is configured."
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
              Saved Gap Analyses ({savedRuns.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {savedRuns.slice(0, 8).map((run) => (
              <SimpleTooltip
                key={run.id}
                label="Load gap analysis"
                description={`${run.paper_ids_json.length} papers • ${new Date(run.created_at).toLocaleString()}`}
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
        <div className="space-y-6">
          <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
            <p className="leading-relaxed text-foreground">{result.scope_disclaimer}</p>
          </div>

          {/* Tier 1: Explicitly Stated Limitations */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              1. Explicitly Stated Limitations ({result.explicit_limitations.length})
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              {result.explicit_limitations.map((lim) => (
                <GlassCard key={lim.cluster_theme} interactive>
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center justify-between gap-2 text-base">
                      <span>{lim.cluster_theme}</span>
                      <SimpleTooltip asChild={false} label="Supporting corpus papers" description="Authors explicitly reported this limitation">
                        <Badge variant="outline" className="cursor-default">
                          {lim.supporting_paper_ids.length} paper(s)
                        </Badge>
                      </SimpleTooltip>
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3 text-sm text-muted-foreground">
                    <p>{lim.description}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {lim.citations.map((cit) => (
                        <HoverCard
                          key={`${lim.cluster_theme}-${cit.chunk_id}`}
                          side="top"
                          content={
                            <div className="space-y-1">
                              <p className="font-semibold">
                                [{cit.source_label}] {cit.paper_title}
                              </p>
                              <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                                {cit.section_name} • p. {cit.page_number}
                              </p>
                              {cit.snippet && (
                                <p className="line-clamp-4 text-[11px] leading-relaxed">
                                  "{cit.snippet}"
                                </p>
                              )}
                            </div>
                          }
                        >
                          <Link
                            to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                            className="rq-zoom-btn inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs hover:border-primary hover:text-primary"
                          >
                            [{cit.source_label}] p. {cit.page_number}
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        </HoverCard>
                      ))}
                    </div>
                  </CardContent>
                </GlassCard>
              ))}
            </div>
          </section>

          {/* Tier 2: Observed Cross-Paper Patterns */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              2. Observed Cross-Paper Patterns ({result.observed_cross_paper_patterns.length})
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              {result.observed_cross_paper_patterns.map((pat) => (
                <GlassCard key={pat.pattern_title} interactive>
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-base">
                        <AlertTriangle className="rq-zoom-icon h-4 w-4 text-primary" />
                        {pat.pattern_title}
                      </CardTitle>
                      <SimpleTooltip asChild={false} label="Pattern classification" description="Observed divergence or recurring methodological theme across selected papers">
                        <Badge variant="secondary" className="cursor-default">
                          {pat.pattern_type.replace("_", " ")}
                        </Badge>
                      </SimpleTooltip>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-sm text-muted-foreground">
                    <p>{pat.description}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {pat.citations.map((cit) => (
                        <HoverCard
                          key={`${pat.pattern_title}-${cit.chunk_id}`}
                          side="top"
                          content={
                            <div className="space-y-1">
                              <p className="font-semibold">
                                [{cit.source_label}] {cit.paper_title}
                              </p>
                              <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                                {cit.section_name} • p. {cit.page_number}
                              </p>
                              {cit.snippet && (
                                <p className="line-clamp-4 text-[11px] leading-relaxed">
                                  "{cit.snippet}"
                                </p>
                              )}
                            </div>
                          }
                        >
                          <Link
                            to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                            className="rq-zoom-btn inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs hover:border-primary hover:text-primary"
                          >
                            [{cit.source_label}] p. {cit.page_number}
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        </HoverCard>
                      ))}
                    </div>
                  </CardContent>
                </GlassCard>
              ))}
            </div>
          </section>

          {/* Tier 3: Hypothetical Research Opportunities */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
              3. Hypothetical Research Opportunities ({result.hypothetical_opportunities.length})
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              {result.hypothetical_opportunities.map((opp) => (
                <GlassCard key={opp.opportunity_title} interactive>
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Lightbulb className="rq-zoom-icon h-4 w-4 text-amber-500" />
                      {opp.opportunity_title}
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Grounded in: {opp.grounded_in_limitation_themes.join(", ") || "Corpus patterns"}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2.5 text-sm">
                    <p className="text-muted-foreground">{opp.rationale}</p>
                    <div className="rounded-lg bg-muted/40 p-2.5 text-xs dark:bg-[#1C1C1C]">
                      <span className="font-semibold">Proposed Direction: </span>
                      {opp.proposed_direction}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {opp.citations.map((cit) => (
                        <HoverCard
                          key={`${opp.opportunity_title}-${cit.chunk_id}`}
                          side="top"
                          content={
                            <div className="space-y-1">
                              <p className="font-semibold">
                                [{cit.source_label}] {cit.paper_title}
                              </p>
                              <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                                {cit.section_name} • p. {cit.page_number}
                              </p>
                              {cit.snippet && (
                                <p className="line-clamp-4 text-[11px] leading-relaxed">
                                  "{cit.snippet}"
                                </p>
                              )}
                            </div>
                          }
                        >
                          <Link
                            to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                            className="rq-zoom-btn inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs hover:border-primary hover:text-primary"
                          >
                            [{cit.source_label}] p. {cit.page_number}
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        </HoverCard>
                      ))}
                    </div>
                  </CardContent>
                </GlassCard>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
