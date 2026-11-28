import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  Bookmark,
  CheckCircle2,
  ExternalLink,
  FolderPlus,
  Folders,
  NotebookPen,
  Plus,
  Trash2,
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
import type { ReadingStatus } from "@/types/api";

type WorkspaceTab = "bookmarks" | "notes" | "collections" | "progress";

export function WorkspacePage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const [activeTab, setActiveTab] = useState<WorkspaceTab>("bookmarks");
  const [bookmarkFilter, setBookmarkFilter] = useState<"all" | "paper" | "passage">("all");
  const [bookmarkPaperId, setBookmarkPaperId] = useState<string>("");
  const [bookmarkLabel, setBookmarkLabel] = useState("");

  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [notePaperId, setNotePaperId] = useState<string>("");
  const [notePage, setNotePage] = useState<string>("");

  const [collectionName, setCollectionName] = useState("");
  const [collectionDesc, setCollectionDesc] = useState("");
  const [collectionColor, setCollectionColor] = useState<"violet" | "emerald" | "blue" | "amber">(
    "violet"
  );
  const [assignPaperByCol, setAssignPaperByCol] = useState<Record<number, string>>({});

  const [progressPaperId, setProgressPaperId] = useState<string>("");
  const [progressStatus, setProgressStatus] = useState<ReadingStatus>("reading");
  const [progressPage, setProgressPage] = useState<string>("1");

  const { data: papers = [] } = useQuery({
    queryKey: ["papers", "", "all"],
    queryFn: () => apiClient.listPapers(),
    retry: 1,
  });

  const {
    data: overview,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["workspace-overview"],
    queryFn: apiClient.getWorkspaceOverview,
    retry: 1,
  });

  const invalidateWorkspace = () => {
    queryClient.invalidateQueries({ queryKey: ["workspace-overview"] });
  };

  const addBookmarkMutation = useMutation({
    mutationFn: () =>
      apiClient.createBookmark({
        paper_id: Number(bookmarkPaperId),
        bookmark_type: "paper",
        label: bookmarkLabel.trim() || undefined,
      }),
    onSuccess: () => {
      setBookmarkLabel("");
      invalidateWorkspace();
      toast({ title: "Paper bookmarked", variant: "success" });
    },
    onError: (err) => {
      toast({
        title: "Bookmark failed",
        description: err instanceof Error ? err.message : "Could not save bookmark",
        variant: "error",
      });
    },
  });

  const deleteBookmarkMutation = useMutation({
    mutationFn: (id: number) => apiClient.deleteBookmark(id),
    onSuccess: () => {
      invalidateWorkspace();
      toast({ title: "Bookmark removed", variant: "default" });
    },
  });

  const createNoteMutation = useMutation({
    mutationFn: () =>
      apiClient.createNote({
        paper_id: notePaperId ? Number(notePaperId) : null,
        page_number: notePage.trim() ? Number(notePage) : null,
        title: noteTitle.trim(),
        content: noteContent.trim(),
      }),
    onSuccess: () => {
      setNoteTitle("");
      setNoteContent("");
      setNotePage("");
      invalidateWorkspace();
      toast({ title: "Research note saved", variant: "success" });
    },
    onError: (err) => {
      toast({
        title: "Could not save note",
        description: err instanceof Error ? err.message : "Validation failed",
        variant: "error",
      });
    },
  });

  const deleteNoteMutation = useMutation({
    mutationFn: (id: number) => apiClient.deleteNote(id),
    onSuccess: () => {
      invalidateWorkspace();
      toast({ title: "Note deleted", variant: "default" });
    },
  });

  const createCollectionMutation = useMutation({
    mutationFn: () =>
      apiClient.createCollection({
        name: collectionName.trim(),
        description: collectionDesc.trim() || undefined,
        color: collectionColor,
      }),
    onSuccess: () => {
      setCollectionName("");
      setCollectionDesc("");
      invalidateWorkspace();
      toast({ title: "Collection created", variant: "success" });
    },
    onError: (err) => {
      toast({
        title: "Could not create collection",
        description: err instanceof Error ? err.message : "Failed",
        variant: "error",
      });
    },
  });

  const deleteCollectionMutation = useMutation({
    mutationFn: (id: number) => apiClient.deleteCollection(id),
    onSuccess: () => {
      invalidateWorkspace();
      toast({ title: "Collection deleted", variant: "default" });
    },
  });

  const addPaperToCollectionMutation = useMutation({
    mutationFn: ({ collectionId, paperId }: { collectionId: number; paperId: number }) =>
      apiClient.addPaperToCollection(collectionId, paperId),
    onSuccess: () => {
      invalidateWorkspace();
      toast({ title: "Added paper to collection", variant: "success" });
    },
  });

  const removePaperFromCollectionMutation = useMutation({
    mutationFn: ({ collectionId, paperId }: { collectionId: number; paperId: number }) =>
      apiClient.removePaperFromCollection(collectionId, paperId),
    onSuccess: () => {
      invalidateWorkspace();
      toast({ title: "Removed paper from collection", variant: "default" });
    },
  });

  const updateProgressMutation = useMutation({
    mutationFn: ({
      paperId,
      status,
      currentPage,
    }: {
      paperId: number;
      status: ReadingStatus;
      currentPage: number;
    }) =>
      apiClient.updateReadingProgress(paperId, {
        status,
        current_page: Math.max(1, currentPage),
      }),
    onSuccess: () => {
      invalidateWorkspace();
      toast({ title: "Reading progress updated", variant: "success" });
    },
  });

  const bookmarks = overview?.bookmarks ?? [];
  const filteredBookmarks = bookmarks.filter((b) =>
    bookmarkFilter === "all" ? true : b.bookmark_type === bookmarkFilter
  );
  const notes = overview?.notes ?? [];
  const collections = overview?.collections ?? [];
  const readingList = overview?.reading_progress ?? [];
  const completedCount = readingList.filter((r) => r.status === "completed").length;

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Personal Research Workspace"
        title="Bookmarks, Notes, Collections & Reading Progress"
        description="Save key papers and passages, capture personal research notes, organize reading collections, and track reading progress."
      />

      {/* KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Saved Bookmarks"
          value={bookmarks.length}
          icon={Bookmark}
          accent="violet"
          description="Bookmarked papers and verified page passages"
        />
        <StatCard
          label="Personal Notes"
          value={notes.length}
          icon={NotebookPen}
          accent="blue"
          description="Paper-linked and general synthesis notes"
        />
        <StatCard
          label="Collections"
          value={collections.length}
          icon={Folders}
          accent="amber"
          description="Thematic paper shelves across your library"
        />
        <StatCard
          label="Papers Completed"
          value={completedCount}
          icon={CheckCircle2}
          accent="emerald"
          description={`${readingList.length} papers currently tracked`}
        />
      </div>

      {/* Section Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-3 dark:border-[#292929]">
        {(
          [
            { id: "bookmarks", label: `Bookmarks (${bookmarks.length})`, icon: Bookmark },
            { id: "notes", label: `Notes (${notes.length})`, icon: NotebookPen },
            { id: "collections", label: `Collections (${collections.length})`, icon: Folders },
            { id: "progress", label: `Reading Progress (${readingList.length})`, icon: BookOpen },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                active
                  ? "border-primary bg-primary/10 text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                  : "border-transparent text-muted-foreground hover:bg-muted/40 dark:hover:bg-[#1C1C1C]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {isError ? (
        <ErrorState
          title="Could not load research workspace"
          description={error instanceof Error ? error.message : "Backend API unavailable."}
          onRetry={() => refetch()}
        />
      ) : isLoading ? (
        <div className="space-y-3">
          <LoadingSkeleton className="h-28 w-full rounded-xl" />
          <LoadingSkeleton className="h-28 w-full rounded-xl" />
        </div>
      ) : (
        <>
          {activeTab === "bookmarks" && (
            <div className="space-y-4">
              <GlassCard>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">Bookmark a Paper</CardTitle>
                  <CardDescription>
                    You can also bookmark individual passages directly inside a Paper&apos;s Chunks tab.
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-wrap gap-2">
                  <Select
                    value={bookmarkPaperId}
                    onChange={(e) => setBookmarkPaperId(e.target.value)}
                    aria-label="Select paper to bookmark"
                  >
                    <option value="">Select a paper…</option>
                    {papers.map((p) => (
                      <option key={p.id} value={String(p.id)}>
                        {p.title}
                      </option>
                    ))}
                  </Select>
                  <Input
                    value={bookmarkLabel}
                    onChange={(e) => setBookmarkLabel(e.target.value)}
                    placeholder="Optional label (e.g., Core baseline)…"
                    className="min-w-[200px] flex-1"
                  />
                  <PrimaryButton
                    disabled={!bookmarkPaperId || addBookmarkMutation.isPending}
                    onClick={() => addBookmarkMutation.mutate()}
                  >
                    <Bookmark className="h-3.5 w-3.5" />
                    Save Bookmark
                  </PrimaryButton>
                </CardContent>
              </GlassCard>

              <div className="flex items-center gap-2">
                {(["all", "paper", "passage"] as const).map((kind) => (
                  <button
                    key={kind}
                    type="button"
                    onClick={() => setBookmarkFilter(kind)}
                    className={`rounded-full border px-2.5 py-1 text-xs capitalize transition-colors ${
                      bookmarkFilter === kind
                        ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C]"
                        : "text-muted-foreground hover:bg-muted/40 dark:border-[#292929]"
                    }`}
                  >
                    {kind}
                  </button>
                ))}
              </div>

              {filteredBookmarks.length === 0 ? (
                <EmptyState
                  title="No bookmarks yet"
                  description="Bookmark a paper above or save passages while inspecting paper chunks."
                />
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {filteredBookmarks.map((bm) => (
                    <GlassCard key={bm.id} interactive>
                      <CardContent className="space-y-2 pt-4 text-xs">
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge variant={bm.bookmark_type === "passage" ? "success" : "secondary"}>
                              {bm.bookmark_type}
                            </Badge>
                            {bm.page_number ? <Badge variant="outline">p. {bm.page_number}</Badge> : null}
                            {bm.section_name ? <Badge variant="outline">{bm.section_name}</Badge> : null}
                          </div>
                          <SimpleTooltip label="Remove bookmark">
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label="Remove bookmark"
                              onClick={() => deleteBookmarkMutation.mutate(bm.id)}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-destructive" />
                            </Button>
                          </SimpleTooltip>
                        </div>
                        <Link
                          to={`/papers/${bm.paper_id}${bm.page_number ? `?page=${bm.page_number}` : ""}`}
                          className="inline-flex items-center gap-1 font-semibold text-foreground hover:text-primary"
                        >
                          <span>{bm.paper_title}</span>
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                        {bm.label && <p className="text-primary">{bm.label}</p>}
                        {bm.passage_text && (
                          <p className="line-clamp-3 rounded border border-border bg-muted/20 p-2 text-muted-foreground dark:border-[#292929] dark:bg-[#1C1C1C]">
                            {bm.passage_text}
                          </p>
                        )}
                      </CardContent>
                    </GlassCard>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "notes" && (
            <div className="space-y-4">
              <GlassCard>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">Add Personal Research Note</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="grid gap-2 sm:grid-cols-3">
                    <Input
                      value={noteTitle}
                      onChange={(e) => setNoteTitle(e.target.value)}
                      placeholder="Note title…"
                      className="sm:col-span-2"
                    />
                    <div className="flex gap-2">
                      <Select
                        value={notePaperId}
                        onChange={(e) => setNotePaperId(e.target.value)}
                        aria-label="Link note to paper"
                      >
                        <option value="">General note</option>
                        {papers.map((p) => (
                          <option key={p.id} value={String(p.id)}>
                            {p.title}
                          </option>
                        ))}
                      </Select>
                      <Input
                        type="number"
                        value={notePage}
                        onChange={(e) => setNotePage(e.target.value)}
                        placeholder="Pg"
                        className="w-16"
                        aria-label="Note page number"
                      />
                    </div>
                  </div>
                  <textarea
                    value={noteContent}
                    onChange={(e) => setNoteContent(e.target.value)}
                    rows={3}
                    placeholder="Capture synthesis observations, methodological critiques, or follow-up hypotheses…"
                    className="w-full rounded-lg border border-input bg-background p-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring dark:border-[#292929] dark:bg-[#151515]"
                  />
                  <PrimaryButton
                    disabled={
                      noteTitle.trim().length === 0 ||
                      noteContent.trim().length === 0 ||
                      createNoteMutation.isPending
                    }
                    onClick={() => createNoteMutation.mutate()}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Save Note
                  </PrimaryButton>
                </CardContent>
              </GlassCard>

              {notes.length === 0 ? (
                <EmptyState
                  title="No personal notes yet"
                  description="Write synthesis notes above linked to any paper and page number."
                />
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {notes.map((note) => (
                    <GlassCard key={note.id}>
                      <CardHeader className="pb-2">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <CardTitle className="text-sm">{note.title}</CardTitle>
                            {note.paper_title && (
                              <Link
                                to={`/papers/${note.paper_id}${
                                  note.page_number ? `?page=${note.page_number}` : ""
                                }`}
                                className="mt-0.5 inline-flex items-center gap-1 text-[11px] text-primary hover:underline"
                              >
                                {note.paper_title}
                                {note.page_number ? ` • p. ${note.page_number}` : ""}
                              </Link>
                            )}
                          </div>
                          <SimpleTooltip label="Delete note">
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label="Delete note"
                              onClick={() => deleteNoteMutation.mutate(note.id)}
                            >
                              <Trash2 className="h-3.5 w-3.5 text-destructive" />
                            </Button>
                          </SimpleTooltip>
                        </div>
                      </CardHeader>
                      <CardContent className="whitespace-pre-wrap text-xs leading-relaxed text-muted-foreground">
                        {note.content}
                      </CardContent>
                    </GlassCard>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "collections" && (
            <div className="space-y-4">
              <GlassCard>
                <CardHeader className="pb-3">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <FolderPlus className="h-4 w-4 text-primary" />
                    Create Paper Collection
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-wrap gap-2">
                  <Input
                    value={collectionName}
                    onChange={(e) => setCollectionName(e.target.value)}
                    placeholder="Collection name (e.g., Hybrid Reranking Core)…"
                    className="min-w-[200px] flex-1"
                  />
                  <Input
                    value={collectionDesc}
                    onChange={(e) => setCollectionDesc(e.target.value)}
                    placeholder="Optional description…"
                    className="min-w-[200px] flex-1"
                  />
                  <Select
                    value={collectionColor}
                    onChange={(e) =>
                      setCollectionColor(e.target.value as "violet" | "emerald" | "blue" | "amber")
                    }
                    aria-label="Collection accent color"
                  >
                    <option value="violet">Violet</option>
                    <option value="emerald">Emerald</option>
                    <option value="blue">Blue</option>
                    <option value="amber">Amber</option>
                  </Select>
                  <PrimaryButton
                    disabled={collectionName.trim().length === 0 || createCollectionMutation.isPending}
                    onClick={() => createCollectionMutation.mutate()}
                  >
                    Create Collection
                  </PrimaryButton>
                </CardContent>
              </GlassCard>

              {collections.length === 0 ? (
                <EmptyState
                  title="No collections created yet"
                  description="Group papers by topic, project milestone, or literature chapter."
                />
              ) : (
                <div className="grid gap-4 lg:grid-cols-2">
                  {collections.map((col) => {
                    const availableToAdd = papers.filter((p) => !col.paper_ids.includes(p.id));
                    const pendingPaperId = assignPaperByCol[col.id] ?? "";
                    return (
                      <GlassCard key={col.id}>
                        <CardHeader className="pb-2">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <CardTitle className="flex items-center gap-2 text-base">
                                <Badge variant="secondary" className="capitalize">
                                  {col.color}
                                </Badge>
                                {col.name}
                              </CardTitle>
                              {col.description && (
                                <CardDescription className="mt-1">{col.description}</CardDescription>
                              )}
                            </div>
                            <SimpleTooltip label="Delete collection">
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label="Delete collection"
                                onClick={() => deleteCollectionMutation.mutate(col.id)}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-destructive" />
                              </Button>
                            </SimpleTooltip>
                          </div>
                        </CardHeader>
                        <CardContent className="space-y-3 text-xs">
                          <div className="flex flex-wrap gap-2">
                            <Select
                              value={pendingPaperId}
                              onChange={(e) =>
                                setAssignPaperByCol((prev) => ({
                                  ...prev,
                                  [col.id]: e.target.value,
                                }))
                              }
                              aria-label={`Add paper to ${col.name}`}
                            >
                              <option value="">Add paper to collection…</option>
                              {availableToAdd.map((p) => (
                                <option key={p.id} value={String(p.id)}>
                                  {p.title}
                                </option>
                              ))}
                            </Select>
                            <Button
                              variant="outline"
                              size="sm"
                              disabled={!pendingPaperId || addPaperToCollectionMutation.isPending}
                              onClick={() =>
                                addPaperToCollectionMutation.mutate({
                                  collectionId: col.id,
                                  paperId: Number(pendingPaperId),
                                })
                              }
                            >
                              Add
                            </Button>
                          </div>

                          {col.papers.length === 0 ? (
                            <p className="text-muted-foreground">No papers in this collection yet.</p>
                          ) : (
                            <div className="space-y-1.5">
                              {col.papers.map((p) => (
                                <div
                                  key={p.paper_id}
                                  className="flex items-center justify-between gap-2 rounded-lg border border-border bg-muted/20 px-2.5 py-1.5 dark:border-[#292929] dark:bg-[#1C1C1C]"
                                >
                                  <Link
                                    to={`/papers/${p.paper_id}`}
                                    className="truncate font-medium text-foreground hover:text-primary"
                                  >
                                    {p.title}
                                  </Link>
                                  <button
                                    type="button"
                                    onClick={() =>
                                      removePaperFromCollectionMutation.mutate({
                                        collectionId: col.id,
                                        paperId: p.paper_id,
                                      })
                                    }
                                    className="text-[11px] text-muted-foreground hover:text-destructive"
                                  >
                                    Remove
                                  </button>
                                </div>
                              ))}
                            </div>
                          )}
                        </CardContent>
                      </GlassCard>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {activeTab === "progress" && (
            <div className="space-y-4">
              <GlassCard>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">Update Reading Progress</CardTitle>
                </CardHeader>
                <CardContent className="flex flex-wrap items-center gap-2">
                  <Select
                    value={progressPaperId}
                    onChange={(e) => setProgressPaperId(e.target.value)}
                    aria-label="Select paper for reading progress"
                  >
                    <option value="">Select a paper…</option>
                    {papers.map((p) => (
                      <option key={p.id} value={String(p.id)}>
                        {p.title}
                      </option>
                    ))}
                  </Select>
                  <Select
                    value={progressStatus}
                    onChange={(e) => setProgressStatus(e.target.value as ReadingStatus)}
                    aria-label="Reading status"
                  >
                    <option value="to_read">To Read</option>
                    <option value="reading">Reading</option>
                    <option value="completed">Completed</option>
                  </Select>
                  <Input
                    type="number"
                    min={1}
                    value={progressPage}
                    onChange={(e) => setProgressPage(e.target.value)}
                    className="w-24"
                    aria-label="Current page number"
                  />
                  <PrimaryButton
                    disabled={!progressPaperId || updateProgressMutation.isPending}
                    onClick={() =>
                      updateProgressMutation.mutate({
                        paperId: Number(progressPaperId),
                        status: progressStatus,
                        currentPage: Number(progressPage) || 1,
                      })
                    }
                  >
                    Save Progress
                  </PrimaryButton>
                </CardContent>
              </GlassCard>

              {readingList.length === 0 ? (
                <EmptyState
                  title="No reading activity tracked yet"
                  description="Set your current page and reading status above or directly while viewing any paper."
                />
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {readingList.map((item) => (
                    <GlassCard key={item.id}>
                      <CardContent className="space-y-2.5 pt-4 text-xs">
                        <div className="flex items-start justify-between gap-2">
                          <Link
                            to={`/papers/${item.paper_id}?page=${item.current_page}`}
                            className="font-semibold text-foreground hover:text-primary"
                          >
                            {item.paper_title}
                          </Link>
                          <Badge
                            variant={
                              item.status === "completed"
                                ? "success"
                                : item.status === "reading"
                                  ? "warning"
                                  : "secondary"
                            }
                          >
                            {item.status.replace("_", " ")}
                          </Badge>
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                          <span>
                            Page {item.current_page}
                            {item.total_pages ? ` of ${item.total_pages}` : ""}
                          </span>
                          <span className="font-semibold tabular-nums text-foreground">
                            {item.progress_percent}%
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-secondary dark:bg-[#1C1C1C]">
                          <div
                            className="h-full rounded-full bg-primary transition-all dark:bg-[#A78BFA]"
                            style={{ width: `${item.progress_percent}%` }}
                          />
                        </div>
                      </CardContent>
                    </GlassCard>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
