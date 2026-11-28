import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { apiClient } from "@/services/apiClient";

describe("DashboardPage Analytics", () => {
  it("renders all live backend statistics and interactive chart views without fabricated defaults", async () => {
    vi.spyOn(apiClient, "getDashboardSummary").mockResolvedValue({
      database_connected: true,
      total_papers: 8,
      processed_papers: 6,
      pending_papers: 2,
      indexed_papers: 5,
      indexed_chunks: 120,
      total_queries: 19,
      total_agent_runs: 4,
      activity_series: [
        { date: "2026-11-20", day: "Fri", uploads: 2, queries: 4 },
        { date: "2026-11-21", day: "Sat", uploads: 1, queries: 6 },
      ],
      recent_uploads: [],
      recent_queries: [],
    });

    vi.spyOn(apiClient, "getGraphStatus").mockResolvedValue({
      mode: "local",
      connected: true,
      total_nodes: 14,
      total_edges: 20,
      node_counts_by_label: { Paper: 6, ResearchTopic: 4, Algorithm: 4 },
      error: null,
    });

    vi.spyOn(apiClient, "exploreGraph").mockResolvedValue({
      nodes: [
        {
          node_id: "topic-1",
          label: "ResearchTopic",
          name: "Hybrid Retrieval",
          canonical_key: "hybrid retrieval",
          paper_id: null,
          properties: {},
        },
      ],
      edges: [
        { source_id: "paper-1", target_id: "topic-1", relation_type: "DISCUSSES", properties: {} },
      ],
    });

    vi.spyOn(apiClient, "listAgentRuns").mockResolvedValue([
      {
        id: 1,
        task_type: "research_gaps",
        routed_agent: "research_gaps",
        query: "Analyze limits",
        paper_ids_json: [1, 2],
        status: "completed",
        result_json: {
          explicit_limitations: [{ cluster_theme: "Latency" }],
          observed_cross_paper_patterns: [{ pattern_type: "conflicting_finding" }],
          hypothetical_opportunities: [{ opportunity_title: "Caching" }],
        },
        latency_ms: 420,
        created_at: new Date().toISOString(),
      },
      {
        id: 2,
        task_type: "compare",
        routed_agent: "compare",
        query: "Compare papers",
        paper_ids_json: [1, 2, 3],
        status: "completed",
        result_json: {
          papers: [{ paper_id: 1 }, { paper_id: 2 }, { paper_id: 3 }],
          comparison_matrix: [{ dimension: "Datasets" }, { dimension: "Metrics" }],
        },
        latency_ms: 510,
        created_at: new Date().toISOString(),
      },
    ]);

    vi.spyOn(apiClient, "listEvaluationRuns").mockResolvedValue([
      {
        id: 10,
        name: "Live Benchmark",
        top_k: 5,
        total_cases: 10,
        architectures_json: ["hybrid_reranked"],
        ragas_status: "completed",
        results_json: [
          {
            architecture: "hybrid_reranked",
            label: "Hybrid + BGE Reranker",
            retrieval: {
              recall_at_k: 0.9,
              precision_at_k: 0.72,
              mrr: 0.85,
              avg_retrieval_latency_ms: 140,
              p95_retrieval_latency_ms: 210,
            },
            citation: {
              citation_correctness: 0.92,
              evidence_coverage: 0.88,
              page_reference_accuracy: 0.86,
              evaluation_mode: "retrieval_provenance",
            },
            ragas: {
              faithfulness: 0.91,
              answer_relevancy: 0.89,
              context_precision: 0.84,
              context_recall: 0.87,
              status: "completed",
              error: null,
            },
            avg_response_latency_ms: 820,
            case_traces: [],
          },
        ],
        notes: null,
        created_at: new Date().toISOString(),
      },
    ]);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Total Papers Uploaded")).toBeInTheDocument();
      expect(screen.getByText("8")).toBeInTheDocument();
      expect(screen.getByText("Indexed Papers")).toBeInTheDocument();
      expect(screen.getByText("Research Topics")).toBeInTheDocument();
      expect(screen.getByText("Research Activity")).toBeInTheDocument();
      expect(screen.getByText("23")).toBeInTheDocument();
      expect(screen.getByText("Processing Status")).toBeInTheDocument();
      expect(screen.getByText("75%")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Uploads Over Time" }));
    expect(screen.getByText("Papers Uploaded Over Time (Last 7 Days)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Comparisons" }));
    expect(screen.getByText("Paper Comparison Metrics")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retrieval Latency (ms)" }));
    expect(screen.getByText(/Latest run: Live Benchmark/)).toBeInTheDocument();
  });

  it("shows honest empty states when graph, agent runs, and evaluation runs have no data", async () => {
    vi.spyOn(apiClient, "getDashboardSummary").mockResolvedValue({
      database_connected: true,
      total_papers: 0,
      processed_papers: 0,
      pending_papers: 0,
      indexed_papers: 0,
      indexed_chunks: 0,
      total_queries: 0,
      total_agent_runs: 0,
      activity_series: [],
      recent_uploads: [],
      recent_queries: [],
    });
    vi.spyOn(apiClient, "getGraphStatus").mockResolvedValue({
      mode: "local",
      connected: true,
      total_nodes: 0,
      total_edges: 0,
      node_counts_by_label: {},
      error: null,
    });
    vi.spyOn(apiClient, "exploreGraph").mockResolvedValue({ nodes: [], edges: [] });
    vi.spyOn(apiClient, "listAgentRuns").mockResolvedValue([]);
    vi.spyOn(apiClient, "listEvaluationRuns").mockResolvedValue([]);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("No 7-day activity recorded yet")).toBeInTheDocument();
      expect(screen.getByText("No Knowledge Graph topics yet")).toBeInTheDocument();
      expect(screen.getByText("No gap analyses recorded yet")).toBeInTheDocument();
      expect(screen.getByText("No RAG evaluation runs executed yet")).toBeInTheDocument();
    });
  });
});
