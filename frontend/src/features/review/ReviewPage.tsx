import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpenCheck, Code2, Download, ExternalLink, FileText, History } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import { MarkdownRenderer } from "@/components/ui/markdown-renderer";
import { SectionHeader } from "@/components/ui/section-header";
import { ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type { AgentRunSummary, LiteratureReviewResult } from "@/types/api";

export function ReviewPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [topic, setTopic] = useState("");
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [result, setResult] = useState<LiteratureReviewResult | null>(null);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [showRawMarkdown, setShowRawMarkdown] = useState(false);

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
    queryKey: ["agent-runs", "literature_review"],
    queryFn: () => apiClient.listAgentRuns("literature_review"),
    retry: 1,
  });

  const savedRuns = pastRuns.filter((run) => run.status === "completed" && run.result_json);

  const reviewMutation = useMutation({
    mutationFn: () =>
      apiClient.generateLiteratureReview({
        topic: topic.trim(),
        paper_ids: selectedIds.length >= 2 ? selectedIds : undefined,
      }),
    onSuccess: (res) => {
      if (res.literature_review_result) {
        setResult(res.literature_review_result);
        setActiveRunId(res.run_id);
      }
      queryClient.invalidateQueries({ queryKey: ["agent-runs", "literature_review"] });
      toast({
        title: "Literature review ready",
        description: `Synthesized ${res.paper_ids.length} papers in ${res.latency_ms} ms.`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Literature review failed",
        description: err instanceof Error ? err.message : "Could not generate review",
        variant: "error",
      });
    },
  });

  const handleLoadRun = (run: AgentRunSummary) => {
    if (!run.result_json) return;
    setResult(run.result_json as unknown as LiteratureReviewResult);
    setActiveRunId(run.id);
    setSelectedIds(run.paper_ids_json ?? []);
  };

  const togglePaper = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : prev.length < 10 ? [...prev, id] : prev
    );
  };

  const handleDownloadMarkdown = () => {
    if (!result) return;
    const blob = new Blob([result.full_review_markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${result.topic.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-review.md`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Multi-Paper Synthesis"
        title="Literature Review Generator"
        description="Cluster corpus findings by theme, trace research evolution, and export formatted Markdown."
      />

      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <BookOpenCheck className="h-4 w-4 text-primary" />
            Structured Literature Review Generator
          </CardTitle>
          <CardDescription>
            Groups papers by theme, compares approaches, summarizes research evolution, and attaches verified citations.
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
                <button
                  key={paper.id}
                  type="button"
                  onClick={() => togglePaper(paper.id)}
                  className={`rounded-full border px-3 py-1 text-xs transition-colors ${
                    selectedIds.includes(paper.id)
                      ? "border-primary bg-primary/10 font-medium text-primary"
                      : "text-muted-foreground hover:bg-muted/40"
                  }`}
                >
                  {paper.title}
                </button>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-2">
            <Input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Enter review topic (e.g., Hybrid Retrieval and Provenance in Academic RAG)…"
              className="min-w-[260px] flex-1"
            />
            <SimpleTooltip
              label="Generate Literature Review"
              description="Synthesize structured thematic groups and research evolution from processed papers"
            >
              <PrimaryButton
                disabled={papers.length < 2 || topic.trim().length < 2 || reviewMutation.isPending}
                onClick={() => reviewMutation.mutate()}
              >
                {reviewMutation.isPending ? "Synthesizing Review…" : "Generate Review"}
              </PrimaryButton>
            </SimpleTooltip>
          </div>

          {reviewMutation.isError && (
            <ErrorState
              title="Literature review agent failed"
              description={
                reviewMutation.error instanceof Error
                  ? reviewMutation.error.message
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
              Saved Literature Reviews ({savedRuns.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {savedRuns.slice(0, 8).map((run) => (
              <SimpleTooltip
                key={run.id}
                label="Load saved review"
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
          <SectionHeader
            eyebrow="Academic Synthesis"
            title={result.topic}
            description="Structured thematic synthesis with verified inline citations."
          />

          <GlassCard>
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle className="text-lg">{result.topic}</CardTitle>
                <CardDescription>Executive Summary & Research Evolution</CardDescription>
              </div>
              <SimpleTooltip label="Export as Markdown" description="Download complete review report (.md)">
                <Button variant="outline" size="sm" onClick={handleDownloadMarkdown}>
                  <Download className="h-3.5 w-3.5" />
                  Export Markdown
                </Button>
              </SimpleTooltip>
            </CardHeader>
            <CardContent className="space-y-4 text-sm leading-relaxed">
              <p>{result.executive_summary}</p>
              <div className="grid gap-4 border-t pt-4 md:grid-cols-2">
                <div>
                  <h4 className="mb-1 text-xs font-semibold uppercase text-muted-foreground">
                    Comparison of Approaches
                  </h4>
                  <p className="text-muted-foreground">{result.approach_comparison}</p>
                </div>
                <div>
                  <h4 className="mb-1 text-xs font-semibold uppercase text-muted-foreground">
                    Research Evolution
                  </h4>
                  <p className="text-muted-foreground">{result.research_evolution}</p>
                </div>
              </div>
            </CardContent>
          </GlassCard>

          <div className="grid gap-4 md:grid-cols-2">
            {result.topic_groups.map((group) => (
              <GlassCard key={group.theme_name} interactive>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">{group.theme_name}</CardTitle>
                  <CardDescription>{group.description}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-sm">
                  <div className="flex flex-wrap gap-1.5">
                    {group.paper_titles.map((title) => (
                      <Badge key={title} variant="secondary">
                        {title}
                      </Badge>
                    ))}
                  </div>
                  <p className="text-muted-foreground">{group.key_findings}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {group.citations.map((cit) => (
                      <HoverCard
                        key={`${group.theme_name}-${cit.chunk_id}`}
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

          <GlassCard>
            <CardHeader className="flex flex-row items-center justify-between gap-4">
              <CardTitle className="text-base">Full Literature Review</CardTitle>
              <SimpleTooltip
                label={showRawMarkdown ? "Switch to formatted view" : "Inspect raw Markdown"}
                description="Toggle between rendered typography and raw Markdown source"
              >
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowRawMarkdown((prev) => !prev)}
                >
                  {showRawMarkdown ? (
                    <>
                      <FileText className="h-3.5 w-3.5" />
                      Rendered View
                    </>
                  ) : (
                    <>
                      <Code2 className="h-3.5 w-3.5" />
                      Raw Markdown
                    </>
                  )}
                </Button>
              </SimpleTooltip>
            </CardHeader>
            <CardContent>
              {showRawMarkdown ? (
                <pre className="whitespace-pre-wrap rounded-lg bg-muted/30 p-4 font-mono text-xs leading-relaxed dark:bg-[#1C1C1C]">
                  {result.full_review_markdown}
                </pre>
              ) : (
                <div className="rounded-lg border bg-muted/20 p-4 dark:border-[#292929] dark:bg-[#1C1C1C]/60">
                  <MarkdownRenderer
                    content={result.full_review_markdown}
                    citations={result.citations}
                  />
                </div>
              )}
            </CardContent>
          </GlassCard>
        </div>
      )}
    </div>
  );
}
