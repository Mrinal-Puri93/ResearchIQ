import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bookmark,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Layers,
  ListChecks,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { apiClient } from "@/services/apiClient";

type DetailTab = "preview" | "sections" | "chunks" | "references";

export function PaperDetailPage() {
  const { paperId } = useParams();
  const [searchParams] = useSearchParams();
  const requestedPage = Number(searchParams.get("page") || "1");
  const numericId = Number(paperId);
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [activeTab, setActiveTab] = useState<DetailTab>("preview");
  const [sectionFilter, setSectionFilter] = useState("all");
  const [currentPage, setCurrentPage] = useState<number>(
    Number.isFinite(requestedPage) && requestedPage > 0 ? requestedPage : 1
  );
  const [pageInput, setPageInput] = useState<string>(
    String(Number.isFinite(requestedPage) && requestedPage > 0 ? requestedPage : 1)
  );
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string | null>(null);
  const [pdfLoadError, setPdfLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (Number.isFinite(requestedPage) && requestedPage > 0) {
      setCurrentPage(requestedPage);
      setPageInput(String(requestedPage));
    }
  }, [requestedPage]);

  useEffect(() => {
    if (!Number.isFinite(numericId) || numericId <= 0) return;
    let active = true;
    let createdUrl: string | null = null;
    setPdfLoadError(null);
    apiClient
      .fetchPaperPdfBlobUrl(numericId)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        createdUrl = url;
        setPdfBlobUrl(url);
      })
      .catch((err) => {
        if (!active) return;
        setPdfBlobUrl(null);
        setPdfLoadError(err instanceof Error ? err.message : "Could not load PDF preview");
      });

    return () => {
      active = false;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [numericId]);

  const { data: paper, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["paper-detail", numericId],
    queryFn: () => apiClient.getPaperDetail(numericId),
    enabled: Number.isFinite(numericId) && numericId > 0,
  });

  const reprocessMutation = useMutation({
    mutationFn: () => apiClient.reprocessPaper(numericId, true),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["paper-detail", numericId] });
      queryClient.invalidateQueries({ queryKey: ["embedding-status"] });
      toast({
        title: "Vectors reprocessed",
        description: `Indexed ${res.indexed_chunks_count} chunks with ${res.embedding_model}.`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Reprocess failed",
        description: err instanceof Error ? err.message : "Could not reprocess embeddings",
        variant: "error",
      });
    },
  });

  const deleteVectorsMutation = useMutation({
    mutationFn: () => apiClient.deletePaperVectors(numericId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["paper-detail", numericId] });
      queryClient.invalidateQueries({ queryKey: ["embedding-status"] });
      toast({
        title: "Vectors deleted",
        description: "Removed Qdrant vector points for this paper.",
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Vector deletion failed",
        description: err instanceof Error ? err.message : "Could not remove vectors",
        variant: "error",
      });
    },
  });

  const bookmarkPaperMutation = useMutation({
    mutationFn: () =>
      apiClient.createBookmark({
        paper_id: numericId,
        bookmark_type: "paper",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workspace-overview"] });
      toast({ title: "Saved paper to Workspace bookmarks", variant: "success" });
    },
  });

  const bookmarkPassageMutation = useMutation({
    mutationFn: (chunk: {
      chunk_id: string;
      page_number: number;
      section_name: string;
      content: string;
    }) =>
      apiClient.createBookmark({
        paper_id: numericId,
        bookmark_type: "passage",
        chunk_id: chunk.chunk_id,
        page_number: chunk.page_number,
        section_name: chunk.section_name,
        passage_text: chunk.content.slice(0, 1000),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workspace-overview"] });
      toast({ title: "Passage bookmarked in Workspace", variant: "success" });
    },
  });

  const markProgressMutation = useMutation({
    mutationFn: (pageNum: number) => {
      const pages = Math.max(1, paper?.page_count ?? 1);
      return apiClient.updateReadingProgress(numericId, {
        status: pageNum >= pages ? "completed" : "reading",
        current_page: pageNum,
        total_pages: pages,
      });
    },
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["workspace-overview"] });
      toast({
        title: `Reading progress saved (${res.progress_percent}%)`,
        variant: "success",
      });
    },
  });

  if (!Number.isFinite(numericId) || numericId <= 0) {
    return <ErrorState title="Invalid paper ID" description="The requested paper URL is invalid." />;
  }

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-44 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (isError || !paper) {
    return (
      <ErrorState
        title="Unable to load paper details"
        description={error instanceof Error ? error.message : "Paper could not be fetched."}
        onRetry={() => refetch()}
      />
    );
  }

  const totalPages = Math.max(1, paper.page_count ?? 1);
  const clampedPage = Math.max(1, Math.min(totalPages, currentPage));
  const pdfUrl = pdfBlobUrl ? `${pdfBlobUrl}#page=${clampedPage}` : null;

  const jumpToPage = (pageNum: number) => {
    const next = Math.max(1, Math.min(totalPages, pageNum));
    setCurrentPage(next);
    setPageInput(String(next));
    setActiveTab("preview");
  };

  const filteredChunks =
    sectionFilter === "all"
      ? paper.chunks
      : paper.chunks.filter((chunk) => chunk.section_name === sectionFilter);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SimpleTooltip label="Return to My Papers" side="right">
          <Button asChild variant="outline" size="sm">
            <Link to="/papers">
              <ArrowLeft className="h-4 w-4" />
              Back to My Papers
            </Link>
          </Button>
        </SimpleTooltip>
        <div className="flex flex-wrap items-center gap-2">
          <SimpleTooltip
            asChild={false}
            label="PDF extraction engine"
            description="Parser used to extract text blocks, pages, and structural sections"
          >
            <Badge variant="outline" className="cursor-default">
              {paper.extraction_engine || "pymupdf"}
            </Badge>
          </SimpleTooltip>
          <Badge variant={paper.status === "processed" ? "success" : "warning"}>
            {paper.status}
          </Badge>
          <SimpleTooltip
            asChild={false}
            label="Vector Index Coverage"
            description={`${paper.indexed_chunks_count} of ${paper.chunks.length} chunks stored in Qdrant`}
          >
            <Badge
              className="cursor-default"
              variant={
                paper.embedding_status === "indexed"
                  ? "success"
                  : paper.embedding_status === "failed"
                  ? "destructive"
                  : "secondary"
              }
            >
              vectors: {paper.embedding_status} ({paper.indexed_chunks_count}/{paper.chunks.length})
            </Badge>
          </SimpleTooltip>
          <SimpleTooltip
            label="Bookmark Paper"
            description="Save this paper to your Personal Research Workspace"
          >
            <Button
              variant="outline"
              size="sm"
              onClick={() => bookmarkPaperMutation.mutate()}
              disabled={bookmarkPaperMutation.isPending}
            >
              <Bookmark className="h-3.5 w-3.5" />
              Bookmark Paper
            </Button>
          </SimpleTooltip>
          <SimpleTooltip
            label="Save Reading Progress"
            description="Track your current PDF page in your Personal Research Workspace"
          >
            <Button
              variant="outline"
              size="sm"
              onClick={() => markProgressMutation.mutate(clampedPage)}
              disabled={markProgressMutation.isPending}
            >
              <BookOpen className="h-3.5 w-3.5" />
              Track p. {clampedPage}/{totalPages}
            </Button>
          </SimpleTooltip>
          <SimpleTooltip
            label="Re-index Vectors"
            description="Recompute BGE embeddings for this paper in Qdrant"
          >
            <Button
              variant="outline"
              size="sm"
              onClick={() => reprocessMutation.mutate()}
              disabled={reprocessMutation.isPending}
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Re-index Vectors
            </Button>
          </SimpleTooltip>
          <SimpleTooltip
            label="Clear Vectors"
            description="Delete stored Qdrant vectors for this paper without deleting its metadata"
          >
            <Button
              variant="ghost"
              size="sm"
              onClick={() => deleteVectorsMutation.mutate()}
              disabled={deleteVectorsMutation.isPending}
            >
              <Trash2 className="h-3.5 w-3.5 text-destructive" />
              Clear Vectors
            </Button>
          </SimpleTooltip>
        </div>
      </div>

      {/* Metadata Card */}
      <GlassCard>
        <CardHeader>
          <CardTitle className="text-xl leading-snug">{paper.title}</CardTitle>
          <CardDescription>
            {paper.authors || "Authors not detected"}
            {paper.publication_year ? ` • ${paper.publication_year}` : ""}
            {paper.doi ? ` • DOI: ${paper.doi}` : ""}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {paper.abstract && (
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase text-muted-foreground">
                Abstract
              </h4>
              <p className="leading-relaxed text-muted-foreground">{paper.abstract}</p>
            </div>
          )}

          {paper.keywords && paper.keywords.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {paper.keywords.map((kw) => (
                <Badge key={kw} variant="secondary">
                  {kw}
                </Badge>
              ))}
            </div>
          )}

          <div className="grid gap-3 border-t pt-4 text-xs sm:grid-cols-4">
            <div>
              <span className="text-muted-foreground">Pages</span>
              <p className="font-semibold">{paper.page_count ?? "—"}</p>
            </div>
            <div>
              <span className="text-muted-foreground">Sections Identified</span>
              <p className="font-semibold">{paper.sections.length}</p>
            </div>
            <div>
              <span className="text-muted-foreground">Chunks Created</span>
              <p className="font-semibold">{paper.chunks.length}</p>
            </div>
            <div>
              <span className="text-muted-foreground">SHA-256 Digest</span>
              <p className="truncate font-mono">{paper.file_hash.slice(0, 16)}…</p>
            </div>
          </div>
        </CardContent>
      </GlassCard>

      {/* Processing Status Timeline */}
      {paper.processing_events.length > 0 && (
        <GlassCard>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <ListChecks className="h-4 w-4 text-primary" />
              Processing Pipeline Status
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {paper.processing_events.map((evt) => (
              <div
                key={evt.id}
                className="rounded-lg border p-3 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]"
              >
                <div className="flex items-center justify-between font-medium">
                  <span className="capitalize">{evt.stage.replace("_", " ")}</span>
                  <Badge variant="success">{evt.progress_percent}%</Badge>
                </div>
                {evt.message && (
                  <p className="mt-1.5 text-muted-foreground">{evt.message}</p>
                )}
              </div>
            ))}
          </CardContent>
        </GlassCard>
      )}

      {/* Interactive Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b pb-2">
        {(
          [
            { id: "preview", label: "PDF Preview" },
            { id: "sections", label: `Sections (${paper.sections.length})` },
            { id: "chunks", label: `Chunks (${paper.chunks.length})` },
            { id: "references", label: `References (${paper.references?.length ?? 0})` },
          ] as const
        ).map((tab) => (
          <Button
            key={tab.id}
            variant={activeTab === tab.id ? "default" : "ghost"}
            size="sm"
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </Button>
        ))}
      </div>

      {activeTab === "preview" && (
        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <FileText className="h-4 w-4 text-primary" />
                PDF Preview
              </CardTitle>
              <CardDescription>
                {paper.file_name} • Viewing Page {clampedPage} of {totalPages}
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SimpleTooltip label="Previous page" side="bottom">
                <Button
                  variant="outline"
                  size="icon"
                  disabled={clampedPage <= 1}
                  onClick={() => jumpToPage(clampedPage - 1)}
                  aria-label="Previous PDF page"
                >
                  <ChevronLeft className="h-4 w-4" />
                </Button>
              </SimpleTooltip>
              <form
                className="flex items-center gap-1.5"
                onSubmit={(e) => {
                  e.preventDefault();
                  const parsed = Number(pageInput);
                  if (Number.isFinite(parsed)) jumpToPage(parsed);
                }}
              >
                <Input
                  value={pageInput}
                  onChange={(e) => setPageInput(e.target.value)}
                  className="h-8 w-14 text-center text-xs"
                  aria-label="Jump to page number"
                />
                <span className="text-xs text-muted-foreground">/ {totalPages}</span>
              </form>
              <SimpleTooltip label="Next page" side="bottom">
                <Button
                  variant="outline"
                  size="icon"
                  disabled={clampedPage >= totalPages}
                  onClick={() => jumpToPage(clampedPage + 1)}
                  aria-label="Next PDF page"
                >
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </SimpleTooltip>
              {pdfUrl && (
                <SimpleTooltip label="Open raw PDF in a new browser tab" side="bottom">
                  <Button asChild variant="outline" size="sm">
                    <a href={pdfUrl} target="_blank" rel="noreferrer">
                      Open PDF
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </Button>
                </SimpleTooltip>
              )}
            </div>
          </CardHeader>
          <CardContent>
            {pdfLoadError ? (
              <ErrorState title="PDF preview unavailable" description={pdfLoadError} />
            ) : !pdfUrl ? (
              <Skeleton className="h-[680px] w-full rounded-lg" />
            ) : (
              <iframe
                key={pdfUrl}
                src={pdfUrl}
                title={paper.title}
                className="h-[680px] w-full rounded-lg border bg-muted"
              />
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === "sections" && (
        <div className="grid gap-3">
          {paper.sections.map((section) => (
            <GlassCard key={section.id} interactive>
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Layers className="rq-zoom-icon h-4 w-4 text-primary" />
                    {section.section_name}
                  </CardTitle>
                  <SimpleTooltip label="Jump to section in PDF preview" side="left">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => jumpToPage(section.page_start ?? 1)}
                    >
                      Open Pages {section.page_start ?? "?"}–{section.page_end ?? "?"}
                    </Button>
                  </SimpleTooltip>
                </div>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                {section.content_preview || "No text preview available."}
              </CardContent>
            </GlassCard>
          ))}
        </div>
      )}

      {activeTab === "chunks" && (
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <label className="text-xs font-medium text-muted-foreground">
              Filter by section:
            </label>
            <Select
              value={sectionFilter}
              onChange={(e) => setSectionFilter(e.target.value)}
              className="h-8 text-xs"
            >
              <option value="all">All Sections ({paper.chunks.length})</option>
              {paper.sections.map((s) => (
                <option key={s.id} value={s.section_name}>
                  {s.section_name}
                </option>
              ))}
            </Select>
          </div>

          <div className="grid gap-3">
            {filteredChunks.map((chunk) => (
              <GlassCard key={chunk.chunk_id} interactive>
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <Badge variant="secondary">{chunk.section_name}</Badge>
                      <button
                        type="button"
                        onClick={() => jumpToPage(chunk.page_number)}
                        className="rq-zoom-btn rounded-full border px-2.5 py-0.5 font-medium hover:border-primary hover:text-primary"
                      >
                        Page {chunk.page_number}
                      </button>
                      <Badge variant={chunk.is_indexed ? "success" : "secondary"}>
                        {chunk.is_indexed ? "indexed" : "unindexed"}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => bookmarkPassageMutation.mutate(chunk)}
                        className="rq-zoom-btn inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium hover:border-primary hover:text-primary"
                      >
                        <Bookmark className="h-3 w-3" />
                        Bookmark Passage
                      </button>
                      <span className="font-mono text-muted-foreground">
                        {chunk.chunk_id} • {chunk.token_count} tokens
                      </span>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="whitespace-pre-wrap text-sm leading-relaxed">
                  {chunk.content}
                </CardContent>
              </GlassCard>
            ))}
          </div>
        </div>
      )}

      {activeTab === "references" && (
        <GlassCard>
          <CardHeader>
            <CardTitle className="text-base">Extracted References</CardTitle>
          </CardHeader>
          <CardContent>
            {paper.references && paper.references.length > 0 ? (
              <ol className="list-decimal space-y-2 pl-5 text-sm text-muted-foreground">
                {paper.references.map((ref, idx) => (
                  <li key={`${idx}-${ref.slice(0, 20)}`}>{ref}</li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-muted-foreground">
                No structured bibliography entries were detected in this PDF.
              </p>
            )}
          </CardContent>
        </GlassCard>
      )}
    </div>
  );
}
