import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { GraphPage } from "@/features/graph/GraphPage";
import {
  ENTITY_COLORS,
  formatRelationLabel,
  KnowledgeGraphCanvas,
} from "@/features/graph/KnowledgeGraphCanvas";
import { apiClient } from "@/services/apiClient";
import type { GraphEdge, GraphNode } from "@/types/api";

describe("Interactive Research Knowledge Graph", () => {
  it("applies exact semantic node colors and relationship labels", () => {
    expect(ENTITY_COLORS.Paper).toBe("#A78BFA");
    expect(ENTITY_COLORS.Algorithm).toBe("#34D399");
    expect(ENTITY_COLORS.Dataset).toBe("#60A5FA");
    expect(ENTITY_COLORS.Author).toBe("#FBBF24");
    expect(ENTITY_COLORS.ResearchTopic).toBe("#EC4899");

    expect(formatRelationLabel("USES_ALGORITHM")).toBe("uses Algorithm");
    expect(formatRelationLabel("USES_DATASET")).toBe("evaluates Dataset");
    expect(formatRelationLabel("AUTHORED_BY")).toBe("written by Author");
    expect(formatRelationLabel("BELONGS_TO_TOPIC")).toBe("belongs to Topic");
    expect(formatRelationLabel("USES_METHODOLOGY")).toBe("uses Methodology");
    expect(formatRelationLabel("IDENTIFIES_LIMITATION")).toBe("identifies Limitation");
  });

  it("supports zoom, fit, reset, node dragging, legend filtering, and highlighting relationships", () => {
    const nodes: GraphNode[] = [
      { node_id: "paper-1", label: "Paper", name: "RAG Architectures", canonical_key: "p1", paper_id: 1, properties: {} },
      { node_id: "algo-1", label: "Algorithm", name: "BM25", canonical_key: "a1", paper_id: null, properties: {} },
      { node_id: "data-1", label: "Dataset", name: "BEIR", canonical_key: "d1", paper_id: null, properties: {} },
    ];
    const edges: GraphEdge[] = [
      { source_id: "paper-1", target_id: "algo-1", relation_type: "USES_ALGORITHM", properties: {} },
      { source_id: "paper-1", target_id: "data-1", relation_type: "USES_DATASET", properties: {} },
    ];
    const onSelectNode = vi.fn();

    render(
      <KnowledgeGraphCanvas
        nodes={nodes}
        edges={edges}
        selectedNodeId="paper-1"
        onSelectNode={onSelectNode}
      />
    );

    // Highlighted relationship labels visible when Paper node is selected
    expect(screen.getByText("uses Algorithm")).toBeInTheDocument();
    expect(screen.getByText("evaluates Dataset")).toBeInTheDocument();

    // Zoom in & Fit & Reset controls
    expect(screen.getByText("100%")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Zoom in graph" }));
    expect(screen.getByText("115%")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Fit graph to screen" }));
    fireEvent.click(screen.getByRole("button", { name: "Reset graph" }));
    expect(screen.getByText("100%")).toBeInTheDocument();

    // Drag node updates position without triggering click selection
    const algoNode = screen.getByRole("button", { name: "Algorithm: BM25" });
    const initialTransform = algoNode.getAttribute("transform");
    fireEvent.pointerDown(algoNode, { button: 0, clientX: 100, clientY: 100 });
    fireEvent.pointerMove(algoNode, { clientX: 160, clientY: 140 });
    fireEvent.pointerUp(algoNode);
    expect(algoNode.getAttribute("transform")).not.toBe(initialTransform);
    expect(onSelectNode).not.toHaveBeenCalled();

    // Normal click triggers onSelectNode
    fireEvent.pointerDown(algoNode, { button: 0, clientX: 160, clientY: 140 });
    fireEvent.pointerUp(algoNode);
    expect(onSelectNode).toHaveBeenCalledWith("algo-1");

    // Interactive color legend toggles category dimming
    fireEvent.click(screen.getByRole("button", { name: /Algorithm \(1\)/ }));
    expect(screen.getByRole("button", { name: "Dataset: BEIR" })).toHaveStyle({ opacity: "0.22" });
  });

  it("integrates GraphPage backend APIs, relationship filtering, and node detail inspector", async () => {
    vi.spyOn(apiClient, "getGraphStatus").mockResolvedValue({
      mode: "local",
      connected: true,
      total_nodes: 2,
      total_edges: 1,
      node_counts_by_label: { Paper: 1, Dataset: 1 },
      error: null,
    });
    vi.spyOn(apiClient, "exploreGraph").mockResolvedValue({
      nodes: [
        { node_id: "paper-1", label: "Paper", name: "RAG Paper", canonical_key: "p1", paper_id: 1, properties: {} },
        { node_id: "data-1", label: "Dataset", name: "WikiEval", canonical_key: "d1", paper_id: null, properties: {} },
      ],
      edges: [
        { source_id: "paper-1", target_id: "data-1", relation_type: "USES_DATASET", properties: {} },
      ],
    });
    vi.spyOn(apiClient, "getSharedEntities").mockResolvedValue([]);
    vi.spyOn(apiClient, "getGraphNodeDetail").mockResolvedValue({
      node: { node_id: "data-1", label: "Dataset", name: "WikiEval", canonical_key: "d1", paper_id: null, properties: {} },
      connected_papers: [
        { paper_id: 1, title: "RAG Paper", relation_type: "USES_DATASET", publication_year: 2025 },
      ],
      neighbors: [],
      edges: [],
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <ToastProvider>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <GraphPage />
          </MemoryRouter>
        </QueryClientProvider>
      </ToastProvider>
    );

    const datasetNode = await screen.findByRole("button", { name: "Dataset: WikiEval" });
    fireEvent.pointerDown(datasetNode, { button: 0, clientX: 50, clientY: 50 });
    fireEvent.pointerUp(datasetNode);

    await waitFor(() => {
      expect(screen.getByText("Connected Papers (1)")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /RAG Paper/ })).toBeInTheDocument();
    });

    // Filtering to an unused relationship displays honest EmptyState
    fireEvent.change(screen.getByRole("combobox", { name: "Filter by relationship" }), {
      target: { value: "IDENTIFIES_LIMITATION" },
    });
    expect(screen.getByText("No matching relationships found")).toBeInTheDocument();
  });

  it("renders a 90-node / 160-edge graph within performance budget", () => {
    const nodes: GraphNode[] = Array.from({ length: 90 }, (_, idx) => ({
      node_id: `node-${idx}`,
      label: idx < 15 ? "Paper" : idx % 2 === 0 ? "Algorithm" : "Dataset",
      name: `Entity ${idx}`,
      canonical_key: `e-${idx}`,
      paper_id: idx < 15 ? idx + 1 : null,
      properties: {},
    }));
    const edges: GraphEdge[] = Array.from({ length: 160 }, (_, idx) => ({
      source_id: `node-${idx % 15}`,
      target_id: `node-${15 + (idx % 75)}`,
      relation_type: idx % 2 === 0 ? "USES_ALGORITHM" : "USES_DATASET",
      properties: {},
    }));

    const start = performance.now();
    render(
      <KnowledgeGraphCanvas
        nodes={nodes}
        edges={edges}
        selectedNodeId={null}
        onSelectNode={() => {}}
      />
    );
    const elapsed = performance.now() - start;
    expect(screen.getByRole("img", { name: "Research Knowledge Graph" })).toBeInTheDocument();
    expect(elapsed).toBeLessThan(1500);
  });
});
