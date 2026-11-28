import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ExternalLink,
  Network,
  RefreshCw,
  Search,
  Share2,
  Sparkles,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { MarkdownRenderer } from "@/components/ui/markdown-renderer";
import { SectionHeader } from "@/components/ui/section-header";
import { Select } from "@/components/ui/select";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import {
  ENTITY_COLORS,
  formatRelationLabel,
  KnowledgeGraphCanvas,
} from "@/features/graph/KnowledgeGraphCanvas";
import { apiClient } from "@/services/apiClient";
import type { EntityLabel, GraphRAGResponse } from "@/types/api";

const FILTER_LABELS: Array<{ label: string; value: EntityLabel | "" }> = [
  { label: "All Entities", value: "" },
  { label: "Papers", value: "Paper" },
  { label: "Authors", value: "Author" },
  { label: "Algorithms", value: "Algorithm" },
  { label: "Datasets", value: "Dataset" },
  { label: "Topics", value: "ResearchTopic" },
  { label: "Methodologies", value: "Methodology" },
  { label: "Limitations", value: "Limitation" },
];

const RELATION_FILTERS = [
  { label: "All Relationships", value: "" },
  { label: "Paper uses Algorithm", value: "USES_ALGORITHM" },
  { label: "Paper evaluates Dataset", value: "USES_DATASET" },
  { label: "Author writes Paper", value: "AUTHORED_BY" },
  { label: "Paper belongs to Topic", value: "BELONGS_TO_TOPIC" },
  { label: "Paper extends Methodology", value: "USES_METHODOLOGY" },
  { label: "Paper identifies Limitation", value: "IDENTIFIES_LIMITATION" },
  { label: "Cites Paper", value: "CITES" },
  { label: "Extends Paper", value: "EXTENDS" },
] as const;

export function GraphPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [searchParams] = useSearchParams();

  const [labelFilter, setLabelFilter] = useState<EntityLabel | "">("");
  const [relationFilter, setRelationFilter] = useState<string>("");
  const [search, setSearch] = useState(() => searchParams.get("search") ?? "");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [sharedLabel, setSharedLabel] = useState<EntityLabel>("Dataset");
  const [graphRagQuery, setGraphRagQuery] = useState("");
  const [graphRagResult, setGraphRagResult] = useState<GraphRAGResponse | null>(null);

  const { data: status } = useQuery({
    queryKey: ["graph-status"],
    queryFn: apiClient.getGraphStatus,
    retry: 1,
  });

  const {
    data: view,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["graph-explore", labelFilter, search],
    queryFn: () => apiClient.exploreGraph({ label: labelFilter, search }),
    retry: 1,
  });

  const filteredView = useMemo(() => {
    if (!view) return { nodes: [], edges: [] };
    if (!relationFilter) return view;
    const edges = view.edges.filter((edge) => edge.relation_type === relationFilter);
    const activeNodeIds = new Set<string>();
    for (const edge of edges) {
      activeNodeIds.add(edge.source_id);
      activeNodeIds.add(edge.target_id);
    }
    const nodes = view.nodes.filter((node) => activeNodeIds.has(node.node_id));
    return { nodes, edges };
  }, [relationFilter, view]);

  const {
    data: nodeDetail,
    isLoading: nodeDetailLoading,
    isError: nodeDetailError,
  } = useQuery({
    queryKey: ["graph-node", selectedNodeId],
    queryFn: () => apiClient.getGraphNodeDetail(selectedNodeId!),
    enabled: selectedNodeId !== null,
  });

  const { data: sharedEntities = [] } = useQuery({
    queryKey: ["graph-shared", sharedLabel],
    queryFn: () => apiClient.getSharedEntities(sharedLabel),
    retry: 1,
  });

  const extractAllMutation = useMutation({
    mutationFn: apiClient.extractAllPapersGraph,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["graph-status"] });
      queryClient.invalidateQueries({ queryKey: ["graph-explore"] });
      queryClient.invalidateQueries({ queryKey: ["graph-shared"] });
      toast({
        title: "Knowledge Graph updated",
        description: `Extracted entities from ${res.length} processed paper(s).`,
        variant: "success",
      });
    },
    onError: (err) => {
      toast({
        title: "Graph extraction failed",
        description: err instanceof Error ? err.message : "Could not extract entities",
        variant: "error",
      });
    },
  });

  const graphRagMutation = useMutation({
    mutationFn: (query: string) => apiClient.runGraphRAG({ query }),
    onSuccess: (res) => setGraphRagResult(res),
    onError: (err) => {
      toast({
        title: "Graph RAG query failed",
        description: err instanceof Error ? err.message : "Check Neo4j/Graph and Gemini configuration",
        variant: "error",
      });
    },
  });

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Entity Intelligence"
        title="Research Knowledge Graph"
        description="Visualize extracted entities, shared methodologies, and Graph RAG reasoning paths."
      />

      {/* Status & Build Bar */}
      <GlassCard>
        <CardHeader className="flex flex-wrap items-center justify-between gap-4 pb-3 sm:flex-row">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Network className="h-4 w-4 text-primary" />
              Research Knowledge Graph
            </CardTitle>
            <CardDescription>
              Explore Papers, Authors, Algorithms, Datasets, Research Topics, Methodologies, and Limitations
            </CardDescription>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {status && (
              <>
                <SimpleTooltip
                  asChild={false}
                  side="bottom"
                  label="Graph Storage Status"
                  description={`Running in ${status.mode} mode for paper-entity relationships`}
                >
                  <Badge variant={status.connected ? "success" : "warning"} className="cursor-default">
                    {status.connected
                      ? `Graph Connected (${status.mode})`
                      : `Graph Unavailable (${status.mode})`}
                  </Badge>
                </SimpleTooltip>
                <SimpleTooltip
                  asChild={false}
                  side="bottom"
                  label="Graph Size"
                  description={`${status.total_nodes} entities linked by ${status.total_edges} edges`}
                >
                  <Badge variant="outline" className="cursor-default">
                    {status.total_nodes} nodes • {status.total_edges} edges
                  </Badge>
                </SimpleTooltip>
              </>
            )}
            <SimpleTooltip
              label="Build or Refresh Graph"
              description="Extract Authors, Algorithms, Datasets, Topics, and Limitations from processed papers"
              side="bottom"
            >
              <PrimaryButton
                size="sm"
                onClick={() => extractAllMutation.mutate()}
                disabled={extractAllMutation.isPending}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {extractAllMutation.isPending ? "Extracting…" : "Build / Refresh Graph"}
              </PrimaryButton>
            </SimpleTooltip>
          </div>
        </CardHeader>

        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-[220px] flex-1 sm:max-w-sm">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter nodes by paper, algorithm, dataset, or author…"
                className="pl-9"
              />
            </div>

            <Select
              value={relationFilter}
              onChange={(e) => setRelationFilter(e.target.value)}
              aria-label="Filter by relationship"
              className="text-xs"
            >
              {RELATION_FILTERS.map((rf) => (
                <option key={rf.label} value={rf.value}>
                  {rf.label}
                </option>
              ))}
            </Select>

            <div className="flex flex-wrap gap-1.5">
              {FILTER_LABELS.map((item) => (
                <SimpleTooltip
                  key={item.label}
                  label={`Filter: ${item.label}`}
                  description={
                    item.value
                      ? `Show only ${item.value} nodes and direct links`
                      : "Display every extracted node category"
                  }
                >
                  <button
                    type="button"
                    onClick={() => setLabelFilter(item.value)}
                    className={`rq-zoom-btn rounded-full border px-2.5 py-1 text-xs ${
                      labelFilter === item.value
                        ? "border-primary bg-primary/10 font-medium text-primary dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C] dark:text-[#A78BFA]"
                        : "text-muted-foreground hover:bg-muted/40 dark:border-[#292929] dark:hover:bg-[#1C1C1C]"
                    }`}
                  >
                    {item.label}
                  </button>
                </SimpleTooltip>
              ))}
            </div>
          </div>
        </CardContent>
      </GlassCard>

      {/* Main Graph + Node Inspector */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {isError ? (
            <ErrorState
              title="Knowledge Graph unavailable"
              description={
                error instanceof Error
                  ? error.message
                  : "Ensure Neo4j is running (or NEO4J_MODE=local is configured)."
              }
              onRetry={() => refetch()}
            />
          ) : isLoading ? (
            <Card className="p-6">
              <LoadingSkeleton className="h-[460px] w-full rounded-xl" />
            </Card>
          ) : !view || view.nodes.length === 0 ? (
            <EmptyState
              title="Knowledge Graph is empty"
              description="Upload and process papers in My Papers, then click 'Build / Refresh Graph' to extract entities and relationships."
            />
          ) : filteredView.nodes.length === 0 ? (
            <EmptyState
              title="No matching relationships found"
              description="Adjust your relationship filter or search query to reveal connected entities."
              action={
                <Button size="sm" variant="outline" onClick={() => setRelationFilter("")}>
                  Clear relationship filter
                </Button>
              }
            />
          ) : (
            <KnowledgeGraphCanvas
              nodes={filteredView.nodes}
              edges={filteredView.edges}
              selectedNodeId={selectedNodeId}
              onSelectNode={(id) => setSelectedNodeId(id)}
            />
          )}
        </div>

        {/* Right Inspector: Selected Node & Shared Entities */}
        <div className="space-y-4">
          <GlassCard>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Entity & Paper Explorer</CardTitle>
              <CardDescription className="text-xs">
                Click any node in the graph to inspect connected papers and relations
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {selectedNodeId && nodeDetailLoading ? (
                <LoadingSkeleton className="h-24 w-full" count={2} />
              ) : nodeDetailError ? (
                <ErrorState
                  title="Could not load entity details"
                  description="Selected node may not exist in the current workspace graph."
                />
              ) : !nodeDetail ? (
                <p className="text-muted-foreground">
                  No node selected. Click an Algorithm, Dataset, Author, Topic, or Paper node.
                </p>
              ) : (
                <>
                  <div className="rounded-lg border p-3 dark:border-[#292929] dark:bg-[#1C1C1C]">
                    <Badge
                      style={{ backgroundColor: ENTITY_COLORS[nodeDetail.node.label], color: "#080808" }}
                    >
                      {nodeDetail.node.label}
                    </Badge>
                    <p className="mt-1.5 text-sm font-semibold">{nodeDetail.node.name}</p>
                    {nodeDetail.node.paper_id && (
                      <Link
                        to={`/papers/${nodeDetail.node.paper_id}`}
                        className="mt-1 inline-flex items-center gap-1 text-primary underline"
                      >
                        Open Paper Details <ExternalLink className="h-3 w-3" />
                      </Link>
                    )}
                  </div>

                  <div>
                    <p className="mb-1.5 font-semibold">
                      Connected Papers ({nodeDetail.connected_papers.length})
                    </p>
                    <div className="max-h-40 space-y-1.5 overflow-y-auto">
                      {nodeDetail.connected_papers.map((cp) => (
                        <Link
                          key={`${cp.paper_id}-${cp.relation_type}`}
                          to={`/papers/${cp.paper_id}`}
                          className="rq-zoom-card block rounded border p-2 hover:bg-muted/40 dark:border-[#292929] dark:bg-[#151515] dark:hover:bg-[#1C1C1C]"
                        >
                          <p className="font-medium text-foreground">{cp.title}</p>
                          <p className="text-[11px] text-muted-foreground">
                            {formatRelationLabel(cp.relation_type)}
                            {cp.publication_year ? ` • ${cp.publication_year}` : ""}
                          </p>
                        </Link>
                      ))}
                    </div>
                  </div>

                  <div>
                    <p className="mb-1.5 font-semibold">
                      Related Entities ({nodeDetail.neighbors.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {nodeDetail.neighbors.slice(0, 14).map((nbr) => (
                        <button
                          key={nbr.node_id}
                          type="button"
                          onClick={() => setSelectedNodeId(nbr.node_id)}
                          className="rq-zoom-btn rounded border px-2 py-0.5 text-[11px] hover:border-primary dark:border-[#292929] dark:bg-[#151515]"
                        >
                          {nbr.label}: {nbr.name}
                        </button>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </CardContent>
          </GlassCard>

          <GlassCard>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-1.5 text-sm">
                  <Share2 className="h-3.5 w-3.5 text-primary" />
                  Shared Across Papers
                </CardTitle>
                <Select
                  value={sharedLabel}
                  onChange={(e) => setSharedLabel(e.target.value as EntityLabel)}
                  className="h-7 text-xs"
                >
                  <option value="Dataset">Datasets</option>
                  <option value="Algorithm">Algorithms</option>
                  <option value="Author">Authors</option>
                  <option value="ResearchTopic">Topics</option>
                  <option value="Methodology">Methodologies</option>
                </Select>
              </div>
            </CardHeader>
            <CardContent className="max-h-48 space-y-2 overflow-y-auto text-xs">
              {sharedEntities.length === 0 ? (
                <p className="text-muted-foreground">
                  No shared {sharedLabel.toLowerCase()} entities detected across 2+ papers yet.
                </p>
              ) : (
                sharedEntities.map((item) => (
                  <button
                    key={item.node_id}
                    type="button"
                    onClick={() => setSelectedNodeId(item.node_id)}
                    className="w-full rounded-lg border p-2 text-left hover:bg-muted/40"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{item.name}</span>
                      <Badge variant="secondary">{item.paper_ids.length} papers</Badge>
                    </div>
                    <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                      {item.paper_titles.join(" • ")}
                    </p>
                  </button>
                ))
              )}
            </CardContent>
          </GlassCard>
        </div>
      </div>

      {/* Graph RAG Query Panel */}
      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Sparkles className="h-4 w-4 text-primary" />
            Graph RAG (Knowledge Graph + Vector Hybrid Search)
          </CardTitle>
          <CardDescription>
            Combines graph neighborhood traversal with BM25 + Qdrant BGE retrieval and citation verification
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (graphRagQuery.trim().length >= 2) {
                graphRagMutation.mutate(graphRagQuery.trim());
              }
            }}
          >
            <Input
              value={graphRagQuery}
              onChange={(e) => setGraphRagQuery(e.target.value)}
              placeholder="Ask about algorithms, shared datasets, authors, or papers extending prior work…"
            />
            <PrimaryButton
              type="submit"
              disabled={graphRagQuery.trim().length < 2 || graphRagMutation.isPending}
            >
              {graphRagMutation.isPending ? "Running Graph RAG…" : "Ask Graph RAG"}
            </PrimaryButton>
          </form>

          {graphRagResult && (
            <div className="space-y-4 rounded-xl border bg-muted/20 p-4 text-sm dark:border-[#292929] dark:bg-[#1C1C1C]">
              {graphRagResult.graph_paths.length > 0 && (
                <div>
                  <p className="mb-1.5 text-xs font-semibold uppercase text-muted-foreground">
                    Matched Graph Paths ({graphRagResult.graph_paths.length})
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {graphRagResult.graph_paths.slice(0, 8).map((path, idx) => (
                      <Badge key={`${path.source_name}-${idx}`} variant="outline" className="text-[11px]">
                        {path.source_name} —[{path.relation_type}]→ {path.target_name}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}

              <MarkdownRenderer
                content={graphRagResult.answer}
                citations={graphRagResult.citations}
              />

              {graphRagResult.citations.length > 0 && (
                <div className="flex flex-wrap gap-1.5 border-t pt-3">
                  {graphRagResult.citations.map((cit) => (
                    <Link
                      key={`${cit.source_label}-${cit.chunk_id}`}
                      to={`/papers/${cit.paper_id}?page=${cit.page_number}`}
                      className="inline-flex items-center gap-1 rounded border bg-card px-2 py-0.5 text-xs hover:border-primary hover:text-primary"
                    >
                      [{cit.source_label}] {cit.paper_title} (p. {cit.page_number})
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ))}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </GlassCard>
    </div>
  );
}
