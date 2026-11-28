import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Database,
  Eye,
  FileUp,
  LayoutGrid,
  RefreshCw,
  Search,
  Sparkles,
  Table2,
  Trash2,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { Select } from "@/components/ui/select";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { UploadPaperModal } from "@/features/papers/UploadPaperModal";
import { apiClient } from "@/services/apiClient";
import type { PaperListItem, SemanticSearchResponse } from "@/types/api";

type SortKey = "created_at" | "title" | "publication_year" | "page_count" | "chunk_count";

function SortIcon({
  column,
  sortKey,
  sortDir,
}: {
  column: SortKey;
  sortKey: SortKey;
  sortDir: "asc" | "desc";
}) {
  if (sortKey !== column) return <ArrowUpDown className="ml-1 inline h-3 w-3 opacity-40" />;
  return sortDir === "asc" ? (
    <ArrowUp className="ml-1 inline h-3 w-3 text-primary" />
  ) : (
    <ArrowDown className="ml-1 inline h-3 w-3 text-primary" />
  );
}

export function PapersPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [embeddingFilter, setEmbeddingFilter] = useState("all");
  const [sortKey, setSortKey] = useState<SortKey>("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [viewMode, setViewMode] = useState<"cards" | "table">("cards");
  const [uploadOpen, setUploadOpen] = useState(false);

  const [semanticQuery, setSemanticQuery] = useState("");
  const [semanticResult, setSemanticResult] = useState<SemanticSearchResponse | null>(null);

  const { data: papers, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["papers", search, statusFilter],
    queryFn: () => apiClient.listPapers({ search, status: statusFilter }),
    retry: 1,
  });

  const { data: embeddingOverview } = useQuery({
    queryKey: ["embedding-status"],
    queryFn: apiClient.getEmbeddingStatus,
    retry: 1,
  });

  const deleteMutation = useMutation({
    mutationFn: apiClient.deletePaper,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["papers"] });
      queryClient.invalidateQueries({ queryKey: ["embedding-status"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
      toast({
        title: "Paper deleted",
        description: "Removed paper metadata, Qdrant vectors, graph links, and stored PDF.",
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Delete failed",
        description: err instanceof Error ? err.message : "Could not delete paper",
        variant: "error",
      });
    },
  });

  const reindexMutation = useMutation({
    mutationFn: ({ paperId, force }: { paperId: number; force: boolean }) =>
      apiClient.indexPaperEmbeddings(paperId, force),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["papers"] });
      queryClient.invalidateQueries({ queryKey: ["embedding-status"] });
      toast({
        title: "Embeddings indexed",
        description: `${res.newly_embedded} embedded, ${res.skipped_unchanged} unchanged skipped.`,
        variant: "success",
      });
    },
    onError: (err) => {
      queryClient.invalidateQueries({ queryKey: ["papers"] });
      toast({
        title: "Embedding indexing failed",
        description: err instanceof Error ? err.message : "Could not index paper vectors",
        variant: "error",
      });
    },
  });

  const searchMutation = useMutation({
    mutationFn: (query: string) => apiClient.semanticSearch({ query, limit: 6 }),
    onSuccess: (data) => setSemanticResult(data),
    onError: (err) => {
      toast({
        title: "Semantic search failed",
        description: err instanceof Error ? err.message : "Could not execute vector search",
        variant: "error",
      });
    },
  });

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "title" ? "asc" : "desc");
    }
  };

  const sortedPapers: PaperListItem[] = useMemo(() => {
    if (!papers) return [];
    const filtered =
      embeddingFilter === "all"
        ? papers
        : papers.filter((p) => p.embedding_status === embeddingFilter);

    return [...filtered].sort((a, b) => {
      let cmp = 0;
      if (sortKey === "title") {
        cmp = a.title.localeCompare(b.title);
      } else if (sortKey === "publication_year") {
        cmp = (a.publication_year ?? 0) - (b.publication_year ?? 0);
      } else if (sortKey === "page_count") {
        cmp = (a.page_count ?? 0) - (b.page_count ?? 0);
      } else if (sortKey === "chunk_count") {
        cmp = a.chunk_count - b.chunk_count;
      } else {
        cmp = new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      }
      return sortDir === "asc" ? cmp : -cmp;
    });
  }, [papers, embeddingFilter, sortKey, sortDir]);

  const indexProgressPct =
    embeddingOverview && embeddingOverview.total_chunks > 0
      ? Math.round((embeddingOverview.indexed_chunks / embeddingOverview.total_chunks) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Corpus Management"
        title="Research Library"
        description="Upload academic PDFs, inspect vector index status, and run semantic search across sections."
      />

      {/* Vector Indexing Progress & Status Overview */}
      {embeddingOverview && (
        <GlassCard>
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Database className="h-4 w-4 text-primary" />
                  Vector Index & BGE Embeddings
                </CardTitle>
                <CardDescription>
                  Model: <code className="font-mono text-xs">{embeddingOverview.embedding_model}</code>{" "}
                  • Collection:{" "}
                  <code className="font-mono text-xs">{embeddingOverview.qdrant_collection}</code>
                  {embeddingOverview.vector_dimension
                    ? ` (${embeddingOverview.vector_dimension}d)`
                    : ""}
                </CardDescription>
              </div>
              <Badge variant={embeddingOverview.qdrant_connected ? "success" : "warning"}>
                {embeddingOverview.qdrant_connected
                  ? `Qdrant Ready (${embeddingOverview.qdrant_mode})`
                  : "Qdrant Unavailable"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 text-xs sm:grid-cols-3">
              <div className="rounded-lg border p-3 dark:border-[#292929] dark:bg-[#1C1C1C]">
                <span className="text-muted-foreground">Indexed Papers</span>
                <p className="mt-1 text-lg font-bold tabular-nums">
                  {embeddingOverview.indexed_papers} / {embeddingOverview.total_papers}
                </p>
              </div>
              <div className="rounded-lg border p-3 dark:border-[#292929] dark:bg-[#1C1C1C]">
                <span className="text-muted-foreground">Indexed Chunks</span>
                <p className="mt-1 text-lg font-bold tabular-nums">
                  {embeddingOverview.indexed_chunks} / {embeddingOverview.total_chunks}
                </p>
              </div>
              <div className="rounded-lg border p-3 dark:border-[#292929] dark:bg-[#1C1C1C]">
                <span className="text-muted-foreground">Qdrant Stored Points</span>
                <p className="mt-1 text-lg font-bold tabular-nums">{embeddingOverview.points_count}</p>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">Corpus Indexing Progress</span>
                <span className="font-medium tabular-nums">{indexProgressPct}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-secondary dark:bg-[#1C1C1C]">
                <div
                  className="h-full bg-primary transition-all duration-300 dark:bg-[#A78BFA]"
                  style={{ width: `${indexProgressPct}%` }}
                />
              </div>
            </div>
          </CardContent>
        </GlassCard>
      )}

      {/* Semantic Vector Search */}
      <GlassCard>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Sparkles className="h-4 w-4 text-primary" />
            Semantic Vector Search (Qdrant + BGE)
          </CardTitle>
          <CardDescription>
            Search indexed chunks by meaning and jump straight to the matching page
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (semanticQuery.trim().length >= 2) {
                searchMutation.mutate(semanticQuery.trim());
              }
            }}
          >
            <Input
              value={semanticQuery}
              onChange={(e) => setSemanticQuery(e.target.value)}
              placeholder="Search concepts, methods, datasets, or findings across indexed papers…"
            />
            <SimpleTooltip
              label="Semantic Vector Search"
              description="Query Qdrant dense embeddings across all indexed manuscript chunks"
            >
              <PrimaryButton
                type="submit"
                disabled={semanticQuery.trim().length < 2 || searchMutation.isPending}
              >
                {searchMutation.isPending ? "Searching…" : "Semantic Search"}
              </PrimaryButton>
            </SimpleTooltip>
          </form>

          {semanticResult && (
            <div className="space-y-2.5">
              <p className="text-xs text-muted-foreground">
                Found {semanticResult.total_hits} matching chunks using{" "}
                <code className="font-mono">{semanticResult.embedding_model}</code>
              </p>
              {semanticResult.hits.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No indexed chunks matched yet. Upload and index papers first.
                </p>
              ) : (
                semanticResult.hits.map((hit) => (
                  <Link
                    key={hit.chunk_id}
                    to={`/papers/${hit.paper_id}?page=${hit.page_number}`}
                    className="rq-zoom-card block rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-foreground">{hit.paper_title}</span>
                      <div className="flex items-center gap-1.5">
                        <Badge variant="secondary">{hit.section_name}</Badge>
                        <Badge variant="outline">p. {hit.page_number}</Badge>
                        <Badge variant="success">score {hit.score.toFixed(3)}</Badge>
                      </div>
                    </div>
                    <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-muted-foreground">
                      {hit.content}
                    </p>
                  </Link>
                ))
              )}
            </div>
          )}
        </CardContent>
      </GlassCard>

      {/* Filter & Upload Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1 sm:max-w-md">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search titles, authors, abstracts, or DOI…"
              className="pl-9"
            />
          </div>

          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by ingestion status"
          >
            <option value="all">All Ingestion Statuses</option>
            <option value="processed">Processed</option>
            <option value="processing">Processing</option>
            <option value="failed">Failed</option>
          </Select>

          <Select
            value={embeddingFilter}
            onChange={(e) => setEmbeddingFilter(e.target.value)}
            aria-label="Filter by vector status"
          >
            <option value="all">All Vector Statuses</option>
            <option value="indexed">Indexed</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
          </Select>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]">
            <SimpleTooltip label="Card Grid View" side="bottom">
              <button
                type="button"
                onClick={() => setViewMode("cards")}
                aria-label="Card grid view"
                className={`rq-zoom-btn inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "cards"
                    ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <LayoutGrid className="h-3.5 w-3.5" />
                Cards
              </button>
            </SimpleTooltip>
            <SimpleTooltip label="Sortable Table View" side="bottom">
              <button
                type="button"
                onClick={() => setViewMode("table")}
                aria-label="Sortable table view"
                className={`rq-zoom-btn inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "table"
                    ? "bg-card text-foreground shadow-sm dark:bg-[#151515] dark:text-[#A78BFA]"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <Table2 className="h-3.5 w-3.5" />
                Table
              </button>
            </SimpleTooltip>
          </div>

          <SimpleTooltip
            label="Upload Research PDF"
            description="Extract sections, pages, metadata, and Qdrant vectors"
            side="left"
          >
            <PrimaryButton onClick={() => setUploadOpen(true)}>
              <FileUp className="h-4 w-4" />
              Upload PDF
            </PrimaryButton>
          </SimpleTooltip>
        </div>
      </div>

      {isError ? (
        <ErrorState
          title="Could not load research paper library"
          description={
            error instanceof Error
              ? error.message
              : "Ensure the FastAPI backend and PostgreSQL database are running."
          }
          onRetry={() => refetch()}
        />
      ) : isLoading ? (
        <Card>
          <CardContent className="p-6">
            <LoadingSkeleton className="h-10 w-full" count={3} />
          </CardContent>
        </Card>
      ) : sortedPapers.length === 0 ? (
        <EmptyState
          title="No matching research papers"
          description="Upload an academic PDF or adjust your search and status filters."
          action={
            <Button onClick={() => setUploadOpen(true)}>
              <FileUp className="h-4 w-4" />
              Upload PDF
            </Button>
          }
        />
      ) : viewMode === "cards" ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {sortedPapers.map((paper) => {
            const chunkPct =
              paper.chunk_count > 0
                ? Math.round((paper.indexed_chunks_count / paper.chunk_count) * 100)
                : 0;

            return (
              <GlassCard
                key={paper.id}
                interactive
                className="flex cursor-pointer flex-col justify-between p-5"
                onClick={() => navigate(`/papers/${paper.id}`)}
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant={paper.status === "processed" ? "success" : "warning"}>
                        {paper.status}
                      </Badge>
                      <Badge
                        variant={
                          paper.embedding_status === "indexed"
                            ? "success"
                            : paper.embedding_status === "failed"
                            ? "destructive"
                            : "secondary"
                        }
                        title={paper.embedding_error ?? undefined}
                      >
                        {paper.embedding_status}
                      </Badge>
                    </div>
                    {paper.publication_year && (
                      <Badge variant="outline" className="tabular-nums">
                        {paper.publication_year}
                      </Badge>
                    )}
                  </div>

                  <HoverCard
                    side="top"
                    triggerClassName="block max-w-full"
                    content={
                      <div className="space-y-1.5">
                        <p className="font-semibold leading-snug">{paper.title}</p>
                        <p className="text-muted-foreground dark:text-[#A1A1AA]">
                          {paper.authors || "Authors not detected"}
                        </p>
                        <p className="font-mono text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                          {paper.file_name}
                        </p>
                      </div>
                    }
                  >
                    <div>
                      <h3 className="line-clamp-2 text-sm font-semibold leading-snug text-foreground">
                        {paper.title}
                      </h3>
                      <p className="mt-1 truncate text-xs text-muted-foreground">
                        {paper.authors || paper.file_name}
                      </p>
                    </div>
                  </HoverCard>

                  <div className="grid grid-cols-3 gap-2 rounded-lg border border-border/70 bg-muted/30 p-2.5 text-[11px] dark:border-[#292929] dark:bg-[#1C1C1C]">
                    <div>
                      <span className="text-muted-foreground">Pages</span>
                      <p className="font-semibold tabular-nums text-foreground">
                        {paper.page_count ?? "—"}
                      </p>
                    </div>
                    <div>
                      <span className="text-muted-foreground">Sections</span>
                      <p className="font-semibold tabular-nums text-foreground">
                        {paper.section_count}
                      </p>
                    </div>
                    <div>
                      <span className="text-muted-foreground">Chunks</span>
                      <p className="font-semibold tabular-nums text-foreground">
                        {paper.indexed_chunks_count}/{paper.chunk_count}
                      </p>
                    </div>
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                      <span>Vector Coverage</span>
                      <span className="font-medium tabular-nums text-foreground">{chunkPct}%</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary dark:bg-[#1C1C1C]">
                      <div
                        className="h-full rounded-full bg-primary transition-all duration-300 dark:bg-[#A78BFA]"
                        style={{ width: `${chunkPct}%` }}
                      />
                    </div>
                  </div>
                </div>

                <div
                  className="mt-4 flex items-center justify-between border-t border-border/70 pt-3 text-xs dark:border-[#292929]"
                  onClick={(e) => e.stopPropagation()}
                >
                  <span className="text-[11px] text-muted-foreground">
                    Added {new Date(paper.created_at).toLocaleDateString()}
                  </span>
                  <div className="inline-flex items-center gap-1">
                    <SimpleTooltip
                      label={paper.embedding_status === "indexed" ? "Re-index vectors" : "Index vectors"}
                      description="Refresh BGE embeddings in Qdrant"
                    >
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7"
                        aria-label="Index / Re-index vectors"
                        disabled={reindexMutation.isPending}
                        onClick={() =>
                          reindexMutation.mutate({
                            paperId: paper.id,
                            force: paper.embedding_status === "indexed",
                          })
                        }
                      >
                        <RefreshCw className="h-3.5 w-3.5 text-primary" />
                      </Button>
                    </SimpleTooltip>
                    <SimpleTooltip label="Inspect paper" description="Open PDF viewer & sections">
                      <Button asChild variant="ghost" size="icon" className="h-7 w-7" aria-label="Inspect paper">
                        <Link to={`/papers/${paper.id}`}>
                          <Eye className="h-3.5 w-3.5" />
                        </Link>
                      </Button>
                    </SimpleTooltip>
                    <SimpleTooltip label="Delete paper" description="Remove manuscript & vectors">
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7"
                        aria-label="Delete paper"
                        disabled={deleteMutation.isPending}
                        onClick={() => deleteMutation.mutate(paper.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-destructive" />
                      </Button>
                    </SimpleTooltip>
                  </div>
                </div>
              </GlassCard>
            );
          })}
        </div>
      ) : (
        <GlassCard>
          <CardHeader>
            <CardTitle className="text-base">Paper Library ({sortedPapers.length})</CardTitle>
            <CardDescription>
              Click column headers to sort or select any manuscript to inspect PDF, sections & chunks
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-xs uppercase text-muted-foreground">
                  <th className="pb-3 pr-4 font-medium">
                    <SimpleTooltip label="Sort by title" description="Order library alphabetically by paper title">
                      <button type="button" onClick={() => toggleSort("title")} className="rq-zoom-btn hover:text-foreground">
                        Title & Authors
                        <SortIcon column="title" sortKey={sortKey} sortDir={sortDir} />
                      </button>
                    </SimpleTooltip>
                  </th>
                  <th className="pb-3 pr-4 font-medium">
                    <SimpleTooltip label="Sort by year" description="Order by publication year">
                      <button
                        type="button"
                        onClick={() => toggleSort("publication_year")}
                        className="rq-zoom-btn hover:text-foreground"
                      >
                        Year
                        <SortIcon column="publication_year" sortKey={sortKey} sortDir={sortDir} />
                      </button>
                    </SimpleTooltip>
                  </th>
                  <th className="pb-3 pr-4 font-medium">
                    <SimpleTooltip label="Sort by length" description="Order by total extracted PDF pages">
                      <button
                        type="button"
                        onClick={() => toggleSort("page_count")}
                        className="rq-zoom-btn hover:text-foreground"
                      >
                        Pages
                        <SortIcon column="page_count" sortKey={sortKey} sortDir={sortDir} />
                      </button>
                    </SimpleTooltip>
                  </th>
                  <th className="pb-3 pr-4 font-medium">
                    <SimpleTooltip label="Sort by chunks" description="Order by section-aware chunk count">
                      <button
                        type="button"
                        onClick={() => toggleSort("chunk_count")}
                        className="rq-zoom-btn hover:text-foreground"
                      >
                        Chunks Indexed
                        <SortIcon column="chunk_count" sortKey={sortKey} sortDir={sortDir} />
                      </button>
                    </SimpleTooltip>
                  </th>
                  <th className="pb-3 pr-4 font-medium">Ingestion</th>
                  <th className="pb-3 pr-4 font-medium">Vectors</th>
                  <th className="pb-3 pr-4 font-medium">
                    <SimpleTooltip label="Sort by upload date" description="Order by when each paper was added">
                      <button
                        type="button"
                        onClick={() => toggleSort("created_at")}
                        className="rq-zoom-btn hover:text-foreground"
                      >
                        Added
                        <SortIcon column="created_at" sortKey={sortKey} sortDir={sortDir} />
                      </button>
                    </SimpleTooltip>
                  </th>
                  <th className="pb-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {sortedPapers.map((paper) => (
                  <tr
                    key={paper.id}
                    className="cursor-pointer transition-colors duration-150 hover:bg-muted/40 dark:hover:bg-[#161616]"
                    onClick={() => navigate(`/papers/${paper.id}`)}
                  >
                    <td className="max-w-sm py-3.5 pr-4">
                      <HoverCard
                        side="right"
                        triggerClassName="block max-w-full"
                        content={
                          <div className="space-y-1.5">
                            <p className="font-semibold leading-snug">{paper.title}</p>
                            <p className="text-muted-foreground dark:text-[#A1A1AA]">
                              {paper.authors || "Authors not detected"}
                              {paper.publication_year ? ` • ${paper.publication_year}` : ""}
                            </p>
                            <div className="flex flex-wrap gap-1.5 pt-1 text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                              <span>{paper.page_count ?? "—"} pages</span>
                              <span>•</span>
                              <span>
                                {paper.indexed_chunks_count}/{paper.chunk_count} chunks indexed
                              </span>
                            </div>
                            <p className="truncate font-mono text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                              {paper.file_name}
                            </p>
                          </div>
                        }
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-foreground">{paper.title}</p>
                          <p className="truncate text-xs text-muted-foreground">
                            {paper.authors || paper.file_name}
                          </p>
                        </div>
                      </HoverCard>
                    </td>
                    <td className="py-3.5 pr-4 text-muted-foreground">
                      {paper.publication_year ?? "—"}
                    </td>
                    <td className="py-3.5 pr-4 text-muted-foreground">
                      {paper.page_count ?? "—"}
                    </td>
                    <td className="py-3.5 pr-4 text-muted-foreground">
                      {paper.indexed_chunks_count} / {paper.chunk_count}
                    </td>
                    <td className="py-3.5 pr-4">
                      <Badge variant={paper.status === "processed" ? "success" : "warning"}>
                        {paper.status}
                      </Badge>
                    </td>
                    <td className="py-3.5 pr-4">
                      <Badge
                        variant={
                          paper.embedding_status === "indexed"
                            ? "success"
                            : paper.embedding_status === "failed"
                            ? "destructive"
                            : "secondary"
                        }
                        title={paper.embedding_error ?? undefined}
                      >
                        {paper.embedding_status}
                      </Badge>
                    </td>
                    <td className="py-3.5 pr-4 text-xs text-muted-foreground">
                      {new Date(paper.created_at).toLocaleDateString()}
                    </td>
                    <td className="py-3.5 text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="inline-flex items-center gap-1">
                        <SimpleTooltip
                          label={paper.embedding_status === "indexed" ? "Re-index vectors" : "Index vectors"}
                          description="Generate or refresh BGE chunk embeddings in Qdrant"
                        >
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label="Index / Re-index vectors"
                            disabled={reindexMutation.isPending}
                            onClick={() =>
                              reindexMutation.mutate({
                                paperId: paper.id,
                                force: paper.embedding_status === "indexed",
                              })
                            }
                          >
                            <RefreshCw className="h-4 w-4 text-primary" />
                          </Button>
                        </SimpleTooltip>
                        <SimpleTooltip
                          label="Inspect paper"
                          description="Open PDF viewer, sections, chunks & references"
                        >
                          <Button asChild variant="ghost" size="icon" aria-label="Inspect paper">
                            <Link to={`/papers/${paper.id}`}>
                              <Eye className="h-4 w-4" />
                            </Link>
                          </Button>
                        </SimpleTooltip>
                        <SimpleTooltip
                          label="Delete paper"
                          description="Remove manuscript metadata and stored vectors"
                        >
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label="Delete paper"
                            disabled={deleteMutation.isPending}
                            onClick={() => deleteMutation.mutate(paper.id)}
                          >
                            <Trash2 className="h-4 w-4 text-destructive" />
                          </Button>
                        </SimpleTooltip>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </GlassCard>
      )}

      <UploadPaperModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={(paper) => {
          queryClient.invalidateQueries({ queryKey: ["papers"] });
          queryClient.invalidateQueries({ queryKey: ["embedding-status"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
          navigate(`/papers/${paper.id}`);
        }}
      />
    </div>
  );
}
