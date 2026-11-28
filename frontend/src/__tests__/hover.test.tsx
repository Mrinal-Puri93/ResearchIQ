import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { HoverCard } from "@/components/ui/hover-card";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { Sidebar } from "@/components/layout/Sidebar";
import { KnowledgeGraphCanvas } from "@/features/graph/KnowledgeGraphCanvas";
import { AuthProvider } from "@/lib/auth";
import type { GraphEdge, GraphNode } from "@/types/api";

describe("Hover Interaction System", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders SimpleTooltip standalone and opens on keyboard focus", () => {
    render(
      <SimpleTooltip label="Re-index Vectors" description="Refresh BGE embeddings in Qdrant">
        <button type="button">Re-index</button>
      </SimpleTooltip>
    );

    const trigger = screen.getByRole("button", { name: "Re-index" });
    fireEvent.focus(trigger);

    expect(screen.getAllByText("Re-index Vectors").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Refresh BGE embeddings in Qdrant").length).toBeGreaterThan(0);
  });

  it("delays HoverCard opening, prevents flicker when moving pointer onto popup, and closes on Escape", () => {
    render(
      <HoverCard
        openDelay={220}
        closeDelay={120}
        content={
          <div>
            <p>Attention Is All You Need</p>
            <p>Vaswani et al. • 2017</p>
          </div>
        }
      >
        <button type="button">Paper Row</button>
      </HoverCard>
    );

    const trigger = screen.getByRole("button", { name: "Paper Row" });
    fireEvent.mouseEnter(trigger);

    // Before delay expires, popup should not yet mount
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(220);
    });
    const popup = screen.getByRole("dialog");
    expect(popup).toHaveTextContent("Attention Is All You Need");
    expect(popup).toHaveTextContent("Vaswani et al. • 2017");

    // Moving cursor off trigger and onto the popup cancels close timer (no flicker)
    fireEvent.mouseLeave(trigger);
    act(() => {
      vi.advanceTimersByTime(60);
    });
    fireEvent.mouseEnter(popup);
    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    // Pressing Escape dismisses immediately
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps touch taps non-blocking without immediately opening HoverCard", () => {
    render(
      <HoverCard openDelay={150} content={<span>Extra metadata</span>}>
        <a href="/papers/1">Inspect</a>
      </HoverCard>
    );

    const link = screen.getByRole("link", { name: "Inspect" });
    fireEvent.touchStart(link);
    fireEvent.mouseEnter(link);

    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("displays floating node HoverCard popup and enlarges hovered KnowledgeGraphCanvas node", () => {
    const nodes: GraphNode[] = [
      { node_id: "paper-1", label: "Paper", name: "Hybrid RAG Survey", paper_id: 1 },
      { node_id: "algo-1", label: "Algorithm", name: "BGE Reranker", paper_id: null },
    ];
    const edges: GraphEdge[] = [
      { source_id: "paper-1", target_id: "algo-1", relation_type: "USES_ALGORITHM" },
    ];

    render(
      <KnowledgeGraphCanvas
        nodes={nodes}
        edges={edges}
        selectedNodeId={null}
        onSelectNode={() => {}}
      />
    );

    const algoNode = screen.getByRole("button", { name: "Algorithm: BGE Reranker" });
    const zoomWrapper = algoNode.querySelector(".rq-graph-node") as SVGGElement;
    expect(zoomWrapper).toHaveStyle({ transform: "scale(1)" });

    fireEvent.mouseEnter(algoNode);

    expect(zoomWrapper).toHaveAttribute("data-hovered", "true");
    expect(zoomWrapper).toHaveStyle({ transform: "scale(1.08)" });
    const popup = screen.getByRole("status");
    expect(popup).toHaveTextContent("BGE Reranker");
    expect(popup).toHaveTextContent("1 connected");
    expect(popup).toHaveTextContent("uses Algorithm");

    fireEvent.mouseLeave(algoNode);
    expect(zoomWrapper).toHaveStyle({ transform: "scale(1)" });
  });

  it("applies zoom-in hover classes to interactive cards, buttons, and Sidebar navigation items", () => {
    render(
      <MemoryRouter>
        <AuthProvider>
          <Card interactive data-testid="zoom-card">
            <Button>Run Action</Button>
          </Card>
          <Sidebar open={true} onClose={() => {}} />
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByTestId("zoom-card")).toHaveClass("rq-zoom-card");
    expect(screen.getByRole("button", { name: "Run Action" })).toHaveClass("rq-zoom-btn");
    const dashboardLink = screen.getByRole("link", { name: "Dashboard" });
    expect(dashboardLink).toHaveClass("rq-zoom-nav");
    expect(screen.getByRole("link", { name: "Knowledge Graph" })).toHaveClass("rq-zoom-nav");
  });
});
