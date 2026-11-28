import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ComparePage } from "@/features/compare/ComparePage";
import { apiClient } from "@/services/apiClient";

describe("Literature Review Matrix (ComparePage)", () => {
  it("generates matrix with per-cell citations, switches views, and exports CSV/PDF", async () => {
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([
      {
        id: 1,
        title: "Hybrid Search Paper",
        authors: "Alice Zhang",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 10,
        chunk_count: 10,
        page_count: 8,
        file_name: "hybrid.pdf",
        file_size_bytes: 1024,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
      {
        id: 2,
        title: "Chunking Paper",
        authors: "Carlos Mendez",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 12,
        chunk_count: 12,
        page_count: 10,
        file_name: "chunking.pdf",
        file_size_bytes: 2048,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
    ] as never);
    vi.spyOn(apiClient, "listAgentRuns").mockResolvedValue([]);

    const citation = {
      source_label: "S1",
      paper_id: 1,
      paper_title: "Hybrid Search Paper",
      authors: "Alice Zhang",
      page_number: 3,
      section_name: "Methodology",
      chunk_id: "c1",
      snippet: "BM25 + BGE fusion",
      rerank_score: 0.9,
      verified: true,
    };

    vi.spyOn(apiClient, "comparePapers").mockResolvedValue({
      run_id: 42,
      task_type: "compare",
      routed_agent: "compare",
      routing_reason: "Explicit compare",
      status: "completed",
      paper_ids: [1, 2],
      latency_ms: 120,
      qa_result: null,
      literature_review_result: null,
      research_gap_result: null,
      citations: [citation],
      evidence: [],
      comparison_result: {
        cross_paper_synthesis: "Both evaluate hybrid retrieval trade-offs.",
        citations: [citation],
        papers: [
          {
            paper_id: 1,
            paper_title: "Hybrid Search Paper",
            authors: "Alice Zhang",
            publication_year: 2024,
            objectives: "Evaluate hybrid RRF.",
            methodology: "BM25 + BGE fusion.",
            algorithms: ["BM25", "RRF"],
            datasets: ["BEIR"],
            evaluation_metrics: ["MRR@10"],
            results: "Higher recall.",
            limitations: "CPU latency.",
            citations: [citation],
            dimension_citations: { Methodology: [citation] },
          },
          {
            paper_id: 2,
            paper_title: "Chunking Paper",
            authors: "Carlos Mendez",
            publication_year: 2024,
            objectives: "Preserve academic sections.",
            methodology: "AST section split.",
            algorithms: ["PyMuPDF"],
            datasets: ["WikiEval"],
            evaluation_metrics: ["Recall@5"],
            results: "Better attribution.",
            limitations: "Nested tables.",
            citations: [],
            dimension_citations: {},
          },
        ],
        comparison_matrix: [
          {
            dimension: "Methodology",
            values_by_paper: { "1": "BM25 + BGE fusion.", "2": "AST section split." },
            citations_by_paper: { "1": [citation], "2": [] },
          },
        ],
      },
    });

    const exportSpy = vi
      .spyOn(apiClient, "exportComparisonMatrix")
      .mockResolvedValue(new Blob(["test"], { type: "text/csv" }));

    const urlCreate = vi.fn().mockReturnValue("blob:mock");
    const urlRevoke = vi.fn();
    Object.defineProperty(URL, "createObjectURL", { value: urlCreate, writable: true });
    Object.defineProperty(URL, "revokeObjectURL", { value: urlRevoke, writable: true });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={qc}>
          <TooltipProvider>
            <ToastProvider>
              <ComparePage />
            </ToastProvider>
          </TooltipProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );

    const checkboxes = await screen.findAllByRole("checkbox");
    fireEvent.click(checkboxes[0]);
    fireEvent.click(checkboxes[1]);
    fireEvent.click(screen.getByRole("button", { name: /Compare \(2 selected\)/i }));

    expect(await screen.findByText(/Structured Literature Review Matrix/i)).toBeInTheDocument();
    expect(screen.getByText("Evaluate hybrid RRF.")).toBeInTheDocument();

    // Switch layout mode to Dimensions x Papers
    fireEvent.click(screen.getByRole("button", { name: /Dimensions × Papers/i }));
    expect(screen.getByText("Dimension")).toBeInTheDocument();

    // Trigger CSV and PDF exports
    fireEvent.click(screen.getByRole("button", { name: /Export CSV/i }));
    await waitFor(() => expect(exportSpy).toHaveBeenCalledWith(42, "csv"));

    fireEvent.click(screen.getByRole("button", { name: /Export PDF/i }));
    await waitFor(() => expect(exportSpy).toHaveBeenCalledWith(42, "pdf"));
  });
});
