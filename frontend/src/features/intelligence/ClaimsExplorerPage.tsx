import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  FileCheck2,
  HelpCircle,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { Select } from "@/components/ui/select";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";
import type { ClaimSupportStatus } from "@/types/api";

function supportBadge(status: ClaimSupportStatus) {
  if (status === "supported") {
    return (
      <Badge variant="success" className="gap-1">
        <CheckCircle2 className="h-3 w-3" />
        Supported
      </Badge>
    );
  }
  if (status === "uncertain") {
    return (
      <Badge variant="warning" className="gap-1">
        <HelpCircle className="h-3 w-3" />
        Uncertain
      </Badge>
    );
  }
  return (
    <Badge variant="destructive" className="gap-1">
      <AlertCircle className="h-3 w-3" />
      Unsupported
    </Badge>
  );
}

export function ClaimsExplorerPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [focusQuery, setFocusQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [paperFilter, setPaperFilter] = useState<string>("all");
  const [searchText, setSearchText] = useState("");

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
    data: claimsData,
    isLoading: claimsLoading,
    isError: claimsError,
    error: claimsErrObj,
    refetch: refetchClaims,
  } = useQuery({
    queryKey: ["intelligence-claims"],
    queryFn: () => apiClient.listClaims(),
    retry: 1,
  });

  const extractMutation = useMutation({
    mutationFn: () =>
      apiClient.extractClaims({
        paper_ids: selectedIds.length > 0 ? selectedIds : undefined,
        focus_query: focusQuery.trim() || undefined,
      }),
    onSuccess: (res) => {
      queryClient.setQueryData(["intelligence-claims"], res);
      queryClient.invalidateQueries({ queryKey: ["intelligence-claims"] });
      toast({
        title: "Claims extracted & verified",
        description: `Verified ${res.summary.total} claims (${res.summary.supported} supported, ${res.summary.uncertain} uncertain, ${res.summary.unsupported} unsupported).`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Claim extraction failed",
        description: err instanceof Error ? err.message : "Could not extract claims.",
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

  const claims = claimsData?.claims ?? [];
  const summary = claimsData?.summary ?? { total: 0, supported: 0, uncertain: 0, unsupported: 0 };

  const filteredClaims = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return claims.filter((claim) => {
      if (statusFilter !== "all" && claim.support_status !== statusFilter) return false;
      if (paperFilter !== "all" && String(claim.paper_id) !== paperFilter) return false;
      if (
        q &&
        !claim.claim_text.toLowerCase().includes(q) &&
        !claim.paper_title.toLowerCase().includes(q) &&
        !claim.rationale.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [claims, paperFilter, searchText, statusFilter]);

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Evidence Verification"
        title="Claim & Evidence Explorer"
        description="Extract scientific claims, inspect verbatim page-level evidence passages, and distinguish supported findings from uncertain or ungrounded claims."
      />

      {/* Summary Stats */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Extracted Claims"
          value={summary.total}
          icon={FileCheck2}
          accent="violet"
          description="Persisted claim assertions across analyzed papers"
        />
        <StatCard
          label="Supported Claims"
          value={summary.supported}
          icon={CheckCircle2}
          accent="emerald"
          description="Backed by verified metrics or proofs in cited passages"
        />
        <StatCard
          label="Uncertain Claims"
          value={summary.uncertain}
          icon={HelpCircle}
          accent="amber"
          description="Tentative, conditional, or partial empirical backing"
        />
        <StatCard
          label="Unsupported Claims"
          value={summary.unsupported}
          icon={ShieldAlert}
          accent="blue"
          description="No verified quantitative or chunk-level passage support"
        />
      </div>

      {/* Extraction Runner */}
      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Sparkles className="h-4 w-4 text-primary" />
            Extract & Verify Research Claims
          </CardTitle>
          <CardDescription>
            Select 1–10 processed papers (or leave unselected to analyze up to 10 recent processed papers).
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
              <LoadingSkeleton className="h-12 w-full rounded-lg" />
            </div>
          ) : papers.length === 0 ? (
            <EmptyState
              title="No processed papers available"
              description="Upload and process at least one PDF in My Papers to extract and verify claims."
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
                  value={focusQuery}
                  onChange={(e) => setFocusQuery(e.target.value)}
                  placeholder="Optional focus (e.g., latency benchmarks, ablation claims, limitations)…"
                  className="min-w-[240px] flex-1"
                />
                <SimpleTooltip
                  label="Run Claim & Evidence Verification"
                  description="Extract structured claims and verify against retrieved PDF page chunks"
                >
                  <PrimaryButton
                    disabled={papers.length === 0 || extractMutation.isPending}
                    onClick={() => extractMutation.mutate()}
                  >
                    {extractMutation.isPending
                      ? "Extracting & Verifying…"
                      : selectedIds.length > 0
                        ? `Extract Claims (${selectedIds.length})`
                        : `Analyze Corpus (${Math.min(papers.length, 10)})`}
                  </PrimaryButton>
                </SimpleTooltip>
              </div>
            </>
          )}
        </CardContent>
      </GlassCard>

      {/* Filter Toolbar & Claim List */}
      <GlassCard>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="text-base">
                Verified Claims ({filteredClaims.length})
              </CardTitle>
              <CardDescription>
                Filter by evidential status, paper source, or claim keywords.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(["all", "supported", "uncertain", "unsupported"] as const).map((status) => (
                <button
                  key={status}
                  type="button"
                  onClick={() => setStatusFilter(status)}
                  className={`rounded-full border px-2.5 py-1 text-xs capitalize transition-colors ${
                    statusFilter === status
                      ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                      : "text-muted-foreground hover:bg-muted/40 dark:border-[#292929] dark:hover:bg-[#1C1C1C]"
                  }`}
                >
                  {status}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <div className="relative min-w-[220px] flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder="Search claims, rationale, or paper title…"
                className="pl-9"
              />
            </div>
            <Select
              value={paperFilter}
              onChange={(e) => setPaperFilter(e.target.value)}
              aria-label="Filter claims by paper"
            >
              <option value="all">All Papers</option>
              {papers.map((p) => (
                <option key={p.id} value={String(p.id)}>
                  {p.title}
                </option>
              ))}
            </Select>
          </div>

          {claimsError ? (
            <ErrorState
              title="Could not load stored claims"
              description={
                claimsErrObj instanceof Error ? claimsErrObj.message : "Backend API unavailable."
              }
              onRetry={() => refetchClaims()}
            />
          ) : claimsLoading ? (
            <div className="space-y-3">
              <LoadingSkeleton className="h-32 w-full rounded-xl" />
              <LoadingSkeleton className="h-32 w-full rounded-xl" />
            </div>
          ) : filteredClaims.length === 0 ? (
            <EmptyState
              title="No matching claims found"
              description="Run claim extraction above to populate verified paper assertions and page-linked evidence passages."
            />
          ) : (
            <div className="space-y-3">
              {filteredClaims.map((claim) => (
                <div
                  key={claim.id}
                  className="rounded-xl border border-border bg-card/70 p-4 transition-colors dark:border-[#292929] dark:bg-[#151515]"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      {supportBadge(claim.support_status)}
                      <Badge variant="outline" className="capitalize">
                        {claim.claim_type}
                      </Badge>
                      <Badge variant="secondary" className="tabular-nums">
                        {Math.round(claim.confidence_score * 100)}% confidence
                      </Badge>
                    </div>
                    <Link
                      to={`/papers/${claim.paper_id}${
                        claim.page_number ? `?page=${claim.page_number}` : ""
                      }`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                    >
                      <span className="max-w-[260px] truncate">{claim.paper_title}</span>
                      {claim.page_number ? <span>• p. {claim.page_number}</span> : null}
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </Link>
                  </div>

                  <p className="mt-2.5 text-sm font-medium leading-relaxed text-foreground">
                    {claim.claim_text}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground dark:text-[#A1A1AA]">
                    <span className="font-semibold text-foreground">Verification rationale:</span>{" "}
                    {claim.rationale}
                  </p>

                  {claim.evidence_passages.length > 0 && (
                    <div className="mt-3 space-y-2 border-t border-border/60 pt-3 dark:border-[#292929]">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                        Linked Evidence Passages ({claim.evidence_passages.length})
                      </p>
                      <div className="grid gap-2 md:grid-cols-2">
                        {claim.evidence_passages.map((passage) => (
                          <Link
                            key={`${claim.id}-${passage.chunk_id}`}
                            to={`/papers/${passage.paper_id}?page=${passage.page_number}`}
                            className="rq-zoom-card block rounded-lg border border-border bg-muted/30 p-2.5 text-xs hover:border-primary/60 dark:border-[#292929] dark:bg-[#1C1C1C]"
                          >
                            <div className="flex items-center justify-between gap-2 text-[11px]">
                              <span className="font-semibold text-foreground">
                                p. {passage.page_number} • {passage.section_name}
                              </span>
                              <span className="text-emerald-500">Verified passage</span>
                            </div>
                            <p className="mt-1 line-clamp-3 leading-relaxed text-muted-foreground">
                              {passage.snippet}
                            </p>
                          </Link>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </GlassCard>
    </div>
  );
}
