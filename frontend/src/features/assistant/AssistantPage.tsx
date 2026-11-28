import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookMarked,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileCheck2,
  History,
  Layers,
  Plus,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import { MarkdownRenderer } from "@/components/ui/markdown-renderer";
import { SectionHeader } from "@/components/ui/section-header";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type {
  CitationItem,
  PipelineTrace,
  ResearchMessage,
  RetrievedEvidenceItem,
} from "@/types/api";

export function AssistantPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [activeConversationId, setActiveConversationId] = useState<number | null>(null);
  const [selectedPaperIds, setSelectedPaperIds] = useState<number[]>([]);
  const [queryInput, setQueryInput] = useState("");

  const [streamingStage, setStreamingStage] = useState<string | null>(null);
  const [streamingAnswer, setStreamingAnswer] = useState("");
  const [streamingUserQuery, setStreamingUserQuery] = useState<string | null>(null);
  const [streamingError, setStreamingError] = useState<string | null>(null);
  const [failedQuery, setFailedQuery] = useState<string | null>(null);
  const [liveEvidence, setLiveEvidence] = useState<RetrievedEvidenceItem[]>([]);
  const [liveTrace, setLiveTrace] = useState<Partial<PipelineTrace> | null>(null);
  const [expandedEvidenceIds, setExpandedEvidenceIds] = useState<Record<string, boolean>>({});
  const [isStreaming, setIsStreaming] = useState(false);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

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

  const { data: conversations = [], isLoading: conversationsLoading } = useQuery({
    queryKey: ["rag-conversations"],
    queryFn: apiClient.listConversations,
    retry: 1,
  });

  const { data: activeConversation } = useQuery({
    queryKey: ["rag-conversation", activeConversationId],
    queryFn: () => apiClient.getConversation(activeConversationId!),
    enabled: activeConversationId !== null,
  });

  const deleteConversationMutation = useMutation({
    mutationFn: apiClient.deleteConversation,
    onSuccess: (_data, deletedId) => {
      if (activeConversationId === deletedId) {
        setActiveConversationId(null);
      }
      queryClient.invalidateQueries({ queryKey: ["rag-conversations"] });
    },
  });

  const messages: ResearchMessage[] = activeConversation?.messages ?? [];

  useEffect(() => {
    threadEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages.length, streamingAnswer, streamingUserQuery]);
  const latestAssistantMsg = useMemo(
    () => [...messages].reverse().find((m) => m.role === "assistant") ?? null,
    [messages]
  );

  const displayedEvidence: RetrievedEvidenceItem[] =
    liveEvidence.length > 0 ? liveEvidence : latestAssistantMsg?.evidence_json ?? [];
  const displayedTrace: Partial<PipelineTrace> | null =
    liveTrace ?? latestAssistantMsg?.pipeline_trace_json ?? null;

  const togglePaperSelection = (paperId: number) => {
    setSelectedPaperIds((prev) =>
      prev.includes(paperId) ? prev.filter((id) => id !== paperId) : [...prev, paperId]
    );
  };

  const toggleExpandEvidence = (chunkId: string) => {
    setExpandedEvidenceIds((prev) => ({ ...prev, [chunkId]: !prev[chunkId] }));
  };

  const submitQuestion = async (rawQuestion: string) => {
    const trimmed = rawQuestion.trim();
    if (trimmed.length < 2 || isStreaming) return;

    setQueryInput("");
    setIsStreaming(true);
    setStreamingUserQuery(trimmed);
    setStreamingAnswer("");
    setStreamingError(null);
    setFailedQuery(null);
    setStreamingStage("Initializing RAG pipeline…");
    setLiveEvidence([]);
    setLiveTrace(null);

    try {
      await apiClient.streamRagQuery(
        {
          query: trimmed,
          conversation_id: activeConversationId,
          paper_ids: selectedPaperIds.length > 0 ? selectedPaperIds : null,
        },
        {
          onStage: ({ label }) => setStreamingStage(label),
          onEvidence: (data) => {
            setLiveEvidence(data.evidence);
            setLiveTrace({
              rewritten_query: data.rewritten_query,
              vector_hits_count: data.vector_hits_count,
              bm25_hits_count: data.bm25_hits_count,
              fused_candidates_count: data.fused_candidates_count,
              reranked_count: data.evidence.length,
            });
          },
          onToken: (text) => setStreamingAnswer((prev) => prev + text),
          onDone: (result) => {
            setActiveConversationId(result.conversation_id);
            setLiveEvidence(result.evidence);
            setLiveTrace(result.trace);
            setStreamingUserQuery(null);
            setStreamingAnswer("");
            setStreamingStage(null);
            setFailedQuery(null);
            setIsStreaming(false);
            queryClient.invalidateQueries({ queryKey: ["rag-conversations"] });
            queryClient.invalidateQueries({
              queryKey: ["rag-conversation", result.conversation_id],
            });
          },
          onError: (msg) => {
            const safeMsg =
              msg ||
              "The AI model is temporarily unavailable. Your paper data and indexed documents are safe. Please retry in a moment.";
            setStreamingError(safeMsg);
            setFailedQuery(trimmed);
            setQueryInput((prev) => (prev.trim() ? prev : trimmed));
            setStreamingStage(null);
            setIsStreaming(false);
            toast({
              title: "RAG Synthesis Error",
              description: safeMsg,
              variant: "error",
            });
          },
        }
      );
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "The AI model is temporarily unavailable. Your paper data and indexed documents are safe. Please retry in a moment.";
      setStreamingError(msg);
      setFailedQuery(trimmed);
      setQueryInput((prev) => (prev.trim() ? prev : trimmed));
      setStreamingStage(null);
      setIsStreaming(false);
      toast({ title: "Query Failed", description: msg, variant: "error" });
    } finally {
      setIsStreaming(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitQuestion(queryInput);
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Grounded RAG Copilot"
        title="AI Research Assistant"
        description="Query selected manuscripts using Hybrid BM25 + Qdrant BGE retrieval, RRF fusion, and verified page citations."
      />

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left Sidebar: Conversations & Paper Scope */}
      <div className="space-y-4 lg:col-span-3">
        <GlassCard>
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-sm">
                <History className="h-4 w-4 text-primary" />
                Research Sessions
              </CardTitle>
              <SimpleTooltip label="Start new session" description="Create a clean conversation thread" side="bottom">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setActiveConversationId(null);
                    setLiveEvidence([]);
                    setLiveTrace(null);
                    setStreamingError(null);
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  New
                </Button>
              </SimpleTooltip>
            </div>
          </CardHeader>
          <CardContent className="max-h-60 space-y-1.5 overflow-y-auto px-5 py-2">
            {conversationsLoading ? (
              <LoadingSkeleton className="h-8 w-full" count={2} />
            ) : conversations.length === 0 ? (
              <p className="text-xs text-muted-foreground">No saved conversations yet.</p>
            ) : (
              conversations.map((convo) => (
                <div
                  key={convo.id}
                  className={`rq-zoom-card relative flex items-center justify-between gap-1 rounded-lg border px-2.5 py-2 text-xs ${
                    activeConversationId === convo.id
                      ? "border-primary bg-primary/10 text-foreground dark:border-[#A78BFA]/60 dark:bg-[#1C1C1C]"
                      : "bg-card hover:bg-muted/40 dark:border-[#292929] dark:bg-[#151515] dark:hover:bg-[#1C1C1C]"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setActiveConversationId(convo.id);
                      setLiveEvidence([]);
                      setLiveTrace(null);
                      setStreamingError(null);
                    }}
                    className="min-w-0 flex-1 truncate text-left font-medium"
                  >
                    {convo.title}
                  </button>
                  <SimpleTooltip label="Delete conversation" side="right">
                    <button
                      type="button"
                      aria-label="Delete conversation"
                      onClick={() => deleteConversationMutation.mutate(convo.id)}
                      className="rq-zoom-icon rounded p-0.5 text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </SimpleTooltip>
                </div>
              ))
            )}
          </CardContent>
        </GlassCard>

        <GlassCard>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Layers className="h-4 w-4 text-primary" />
              Paper Scope
            </CardTitle>
            <CardDescription className="text-xs">
              {selectedPaperIds.length === 0
                ? "Searching across all processed papers"
                : `Restricted to ${selectedPaperIds.length} selected paper(s)`}
            </CardDescription>
          </CardHeader>
          <CardContent className="max-h-64 space-y-1.5 overflow-y-auto px-5 py-2">
            {papersLoading ? (
              <LoadingSkeleton className="h-9 w-full" count={2} />
            ) : papers.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No processed papers yet.{" "}
                <Link to="/papers" className="text-primary underline">
                  Upload a PDF
                </Link>
                .
              </p>
            ) : (
              <>
                {selectedPaperIds.length > 0 && (
                  <SimpleTooltip label="Clear paper filter" description="Include every processed paper in search" side="right">
                    <Button
                      variant="ghost"
                      size="sm"
                      className="mb-1 h-7 w-full justify-start text-xs"
                      onClick={() => setSelectedPaperIds([])}
                    >
                      Reset to all papers ({papers.length})
                    </Button>
                  </SimpleTooltip>
                )}
                {papers.map((paper) => (
                  <label
                    key={paper.id}
                    className="rq-zoom-card flex cursor-pointer items-start gap-2 rounded-lg border bg-card p-2 text-xs hover:bg-muted/40 dark:hover:bg-[#161616]"
                  >
                    <input
                      type="checkbox"
                      checked={selectedPaperIds.includes(paper.id)}
                      onChange={() => togglePaperSelection(paper.id)}
                      className="mt-0.5 accent-primary"
                    />
                    <span className="line-clamp-2 font-medium">{paper.title}</span>
                  </label>
                ))}
              </>
            )}
          </CardContent>
        </GlassCard>
      </div>

      {/* Center Column: Grounded Research Thread */}
      <Card variant="glass" className="flex min-h-[640px] flex-col overflow-hidden lg:col-span-5">
        <CardHeader className="rq-glass border-b border-border pb-3 dark:border-[#292929] dark:bg-[#151515]/88">
          <div className="flex items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sparkles className="h-4 w-4 text-primary" />
                AI Research Assistant
              </CardTitle>
              <CardDescription className="text-xs">
                Hybrid BM25 + Qdrant BGE + BGE Reranker + Gemini with verified citations
              </CardDescription>
            </div>
            <Badge variant="info">
              {selectedPaperIds.length === 0
                ? `All Papers (${papers.length})`
                : `${selectedPaperIds.length} Selected`}
            </Badge>
          </div>
        </CardHeader>

        <CardContent className="flex flex-1 flex-col justify-between gap-4 pt-4">
          <div className="flex-1 space-y-4 overflow-y-auto pr-1">
            {messages.length === 0 && !streamingUserQuery ? (
              <EmptyState
                title="Ask across your academic corpus"
                description="Ask factual, methodology, or cross-paper synthesis questions. Every answer separates observed evidence from interpretation and provides clickable page citations."
                action={
                  <div className="flex flex-wrap justify-center gap-1.5">
                    {[
                      "Summarize the key methodologies across these papers",
                      "Compare evaluation metrics and datasets used",
                      "What limitations are explicitly reported?",
                    ].map((promptText) => (
                      <button
                        key={promptText}
                        type="button"
                        onClick={() => setQueryInput(promptText)}
                        className="rq-zoom-btn rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground hover:border-primary hover:text-foreground dark:border-[#292929] dark:bg-[#1C1C1C]"
                      >
                        {promptText}
                      </button>
                    ))}
                  </div>
                }
              />
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={
                    msg.role === "user"
                      ? "ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground shadow-sm dark:border dark:border-[#A78BFA]/30 dark:bg-[#1C1C1C] dark:text-white"
                      : "space-y-3 rounded-2xl rounded-tl-sm border border-border bg-muted/30 p-4 text-sm dark:border-[#292929] dark:bg-[#151515]"
                  }
                >
                  <div className="mb-1 flex items-center justify-between gap-2 text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                    <span className="font-semibold text-foreground/80 dark:text-white/90">
                      {msg.role === "user" ? "You" : "ResearchIQ"}
                    </span>
                    {msg.latency_ms !== null && (
                      <span className="tabular-nums">{msg.latency_ms} ms</span>
                    )}
                  </div>

                  {msg.role === "assistant" && msg.insufficient_evidence && (
                    <Badge variant="warning" className="mb-1">
                      Insufficient Evidence Reported
                    </Badge>
                  )}

                  {msg.role === "assistant" ? (
                    <MarkdownRenderer
                      content={msg.content}
                      citations={msg.citations_json ?? []}
                    />
                  ) : (
                    <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
                  )}

                  {msg.role === "assistant" &&
                    msg.citations_json &&
                    msg.citations_json.length > 0 && (
                      <div className="border-t pt-3">
                        <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
                          <FileCheck2 className="h-3.5 w-3.5 text-emerald-500" />
                          Verified Citations ({msg.citations_json.length})
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {msg.citations_json.map((cit: CitationItem) => (
                            <HoverCard
                              key={`${msg.id}-${cit.source_label}-${cit.chunk_id}`}
                              side="top"
                              content={
                                <div className="space-y-1.5">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-semibold">
                                      [{cit.source_label}] {cit.paper_title}
                                    </span>
                                    <Badge variant="outline">p. {cit.page_number}</Badge>
                                  </div>
                                  <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                                    Section: {cit.section_name}
                                  </p>
                                  {cit.snippet && (
                                    <p className="line-clamp-4 rounded border bg-muted/40 p-2 text-[11px] leading-relaxed text-foreground dark:border-[#262626] dark:bg-[#171717]">
                                      "{cit.snippet}"
                                    </p>
                                  )}
                                  <p className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                                    Click to open PDF at page {cit.page_number}
                                  </p>
                                </div>
                              }
                            >
                              <Link
                                to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                                className="rq-zoom-btn inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:border-primary hover:text-primary dark:border-[#292929] dark:bg-[#1C1C1C] dark:hover:border-[#A78BFA]/60"
                              >
                                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 dark:bg-[#34D399]" />
                                <span className="font-semibold text-primary dark:text-[#A78BFA]">
                                  [{cit.source_label}]
                                </span>
                                <span className="max-w-[160px] truncate">{cit.paper_title}</span>
                                <span className="text-muted-foreground">p. {cit.page_number}</span>
                                <ExternalLink className="h-3 w-3" />
                              </Link>
                            </HoverCard>
                          ))}
                        </div>
                      </div>
                    )}
                </div>
              ))
            )}

            {streamingUserQuery && (
              <>
                <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground shadow-sm dark:border dark:border-[#A78BFA]/30 dark:bg-[#1C1C1C] dark:text-white">
                  {streamingUserQuery}
                </div>
                {(isStreaming || streamingAnswer) && (
                  <div className="space-y-2.5 rounded-2xl rounded-tl-sm border border-border bg-muted/30 p-4 text-sm dark:border-[#292929] dark:bg-[#151515]">
                    {isStreaming && (
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className="inline-flex items-center gap-1"
                          aria-label="Assistant typing"
                        >
                          <span className="rq-typing-dot h-1.5 w-1.5 rounded-full bg-primary dark:bg-[#A78BFA]" />
                          <span
                            className="rq-typing-dot h-1.5 w-1.5 rounded-full bg-primary dark:bg-[#A78BFA]"
                            style={{ animationDelay: "160ms" }}
                          />
                          <span
                            className="rq-typing-dot h-1.5 w-1.5 rounded-full bg-primary dark:bg-[#A78BFA]"
                            style={{ animationDelay: "320ms" }}
                          />
                        </span>
                        {streamingStage && <Badge variant="info">{streamingStage}</Badge>}
                      </div>
                    )}
                    {streamingAnswer && <MarkdownRenderer content={streamingAnswer} />}
                  </div>
                )}
              </>
            )}

            {streamingError && (
              <div
                role="alert"
                className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-destructive/40 bg-destructive/10 p-3.5 text-xs text-destructive dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-200"
              >
                <div className="flex min-w-0 flex-1 items-start gap-2.5">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div className="space-y-0.5">
                    <p className="font-semibold">Synthesis could not complete</p>
                    <p className="leading-relaxed">{streamingError}</p>
                  </div>
                </div>
                {failedQuery && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isStreaming}
                    onClick={() => submitQuestion(failedQuery)}
                    className="shrink-0 border-destructive/40 bg-background/60 text-foreground hover:bg-background dark:border-red-500/40 dark:bg-[#151515] dark:text-white"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Retry
                  </Button>
                )}
              </div>
            )}
            <div ref={threadEndRef} />
          </div>

          {papersError && (
            <ErrorState
              title="Unable to load paper scope"
              description={
                papersErrObj instanceof Error
                  ? papersErrObj.message
                  : "Check backend connectivity or sign in under Settings."
              }
              onRetry={() => refetchPapers()}
            />
          )}

          <form
            onSubmit={handleSubmit}
            className="space-y-2 rounded-xl border border-border bg-muted/30 p-2.5 dark:border-[#292929] dark:bg-[#1C1C1C]/70"
          >
            <div className="flex gap-2">
              <Input
                value={queryInput}
                onChange={(e) => setQueryInput(e.target.value)}
                placeholder="Ask a research question across selected papers…"
                disabled={isStreaming}
                className="border-0 bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent"
              />
              <SimpleTooltip
                label="Submit RAG query"
                description="Runs hybrid dense + BM25 search, RRF fusion, reranking, and grounded synthesis"
              >
                <PrimaryButton type="submit" disabled={isStreaming || queryInput.trim().length < 2}>
                  <Send className="h-4 w-4" />
                  {isStreaming ? "Running…" : "Ask"}
                </PrimaryButton>
              </SimpleTooltip>
            </div>
            <div className="flex items-center justify-between px-1 text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
              <span>Grounded answers include clickable page-level source citations</span>
              <span>
                {selectedPaperIds.length === 0
                  ? `Scope: All (${papers.length})`
                  : `Scope: ${selectedPaperIds.length} paper(s)`}
              </span>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Right Column: Expandable Evidence & Pipeline Trace */}
      <Card variant="glass" className="flex max-h-[720px] flex-col overflow-hidden lg:col-span-4">
        <CardHeader className="rq-glass border-b border-border pb-3 dark:border-[#292929] dark:bg-[#151515]/88">
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="h-4 w-4 text-emerald-500 dark:text-[#34D399]" />
            Retrieved Evidence
          </CardTitle>
          <CardDescription className="text-xs">
            Expand passages to inspect exact text, reranker score & source page
          </CardDescription>
        </CardHeader>
        <CardContent className="flex-1 space-y-3 overflow-y-auto pt-4">
          {displayedTrace && (
            <div className="space-y-1.5 rounded-xl border border-border bg-muted/40 p-3 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
              <p className="font-semibold text-foreground">Retrieval & Rerank Trace</p>
              {displayedTrace.rewritten_query && (
                <p className="text-muted-foreground">
                  <span className="font-medium text-foreground">Rewritten:</span>{" "}
                  {displayedTrace.rewritten_query}
                </p>
              )}
              <div className="flex flex-wrap gap-1.5 pt-1">
                <SimpleTooltip asChild={false} label="Vector hits" description="Top dense semantic matches from Qdrant">
                  <Badge variant="info" className="cursor-default">
                    Vector: {displayedTrace.vector_hits_count ?? 0}
                  </Badge>
                </SimpleTooltip>
                <SimpleTooltip asChild={false} label="BM25 hits" description="Exact keyword lexical matches across chunks">
                  <Badge variant="info" className="cursor-default">
                    BM25: {displayedTrace.bm25_hits_count ?? 0}
                  </Badge>
                </SimpleTooltip>
                <SimpleTooltip asChild={false} label="Reciprocal Rank Fusion" description="Merged unique candidates after RRF scoring">
                  <Badge variant="outline" className="cursor-default">
                    RRF: {displayedTrace.fused_candidates_count ?? 0}
                  </Badge>
                </SimpleTooltip>
                <SimpleTooltip asChild={false} label="Cross-encoder reranked" description="Top passages selected by BGE reranker">
                  <Badge variant="success" className="cursor-default">
                    Reranked: {displayedTrace.reranked_count ?? 0}
                  </Badge>
                </SimpleTooltip>
                {displayedTrace.latency_ms !== undefined && (
                  <SimpleTooltip asChild={false} label="End-to-end retrieval latency">
                    <Badge variant="outline" className="cursor-default">
                      {displayedTrace.latency_ms} ms
                    </Badge>
                  </SimpleTooltip>
                )}
              </div>
            </div>
          )}

          {displayedEvidence.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              Submit a research question to inspect hybrid retrieval candidates and BGE cross-encoder scores.
            </p>
          ) : (
            displayedEvidence.map((item, idx) => {
              const isExpanded = Boolean(expandedEvidenceIds[item.chunk_id]);
              return (
                <div key={item.chunk_id} className="rq-zoom-card rounded-lg border bg-card p-3 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <Link
                        to={`/papers/${item.paper_id}?page=${item.page_number}`}
                        className="flex items-center gap-1 font-semibold text-foreground hover:text-primary"
                      >
                        <BookMarked className="rq-zoom-icon h-3.5 w-3.5 shrink-0 text-primary" />
                        <span className="truncate">
                          [S{idx + 1}] {item.paper_title}
                        </span>
                      </Link>
                      <p className="mt-0.5 text-muted-foreground">
                        {item.section_name} • Page {item.page_number}
                        {item.authors ? ` • ${item.authors}` : ""}
                      </p>
                    </div>
                    <SimpleTooltip label={isExpanded ? "Collapse passage" : "Expand full passage"} side="left">
                      <button
                        type="button"
                        onClick={() => toggleExpandEvidence(item.chunk_id)}
                        className="rq-zoom-btn rounded p-1 text-muted-foreground hover:bg-muted dark:hover:bg-[#171717]"
                        aria-label="Toggle full passage"
                      >
                        {isExpanded ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </SimpleTooltip>
                  </div>

                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {item.rerank_score !== null && (
                      <Badge variant="success">Rerank {item.rerank_score.toFixed(3)}</Badge>
                    )}
                    <Badge variant="outline">RRF {item.rrf_score.toFixed(4)}</Badge>
                    {item.vector_score !== null && (
                      <Badge variant="secondary">Vec {item.vector_score.toFixed(3)}</Badge>
                    )}
                    {item.bm25_score !== null && (
                      <Badge variant="secondary">BM25 {item.bm25_score.toFixed(2)}</Badge>
                    )}
                  </div>

                  <p
                    className={`mt-2 whitespace-pre-wrap leading-relaxed text-muted-foreground ${
                      isExpanded ? "" : "line-clamp-3"
                    }`}
                  >
                    {item.content}
                  </p>
                </div>
              );
            })
          )}
        </CardContent>
      </Card>
      </div>
    </div>
  );
}
