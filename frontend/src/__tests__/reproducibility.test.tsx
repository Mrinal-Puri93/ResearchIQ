import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ReproducibilityPage } from "@/features/intelligence/ReproducibilityPage";
import { apiClient } from "@/services/apiClient";

describe("Reproducibility Analyzer", () => {
  it("audits papers and displays extracted configs, hyperparameters, code/dataset refs, and missing details", async () => {
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([
      {
        id: 1,
        title: "Hybrid Setup Study",
        authors: "Alice Zhang",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 8,
        chunk_count: 8,
        page_count: 6,
        file_name: "study.pdf",
        file_size_bytes: 900,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
    ] as never);

    const mockReport = [
      {
        id: 5,
        paper_id: 1,
        paper_title: "Hybrid Setup Study",
        authors: "Alice Zhang",
        publication_year: 2024,
        reproducibility_score: 85,
        reproducibility_level: "high" as const,
        datasets: ["BEIR"],
        model_configs: ["BGE-base"],
        hyperparameters: ["top_k=5", "batch_size=16"],
        metrics: ["MRR@10"],
        experimental_settings: ["CPU inference"],
        missing_details: ["Random seed not reported"],
        code_available: true,
        code_reference: "https://github.com/example/hybrid-rag",
        dataset_links_referenced: true,
        dataset_reference: "https://huggingface.co/datasets/beir",
        summary: "Strong reproducibility with missing seed.",
        citations: [
          {
            source_label: "S1",
            paper_id: 1,
            paper_title: "Hybrid Setup Study",
            authors: "Alice Zhang",
            page_number: 3,
            section_name: "Experiments",
            chunk_id: "c1",
            snippet: "Uses top_k=5 and batch_size=16 on BEIR.",
            rerank_score: 0.9,
            verified: true,
          },
        ],
        created_at: "2026-11-27T00:00:00Z",
      },
    ];

    vi.spyOn(apiClient, "listReproducibilityReports")
      .mockResolvedValueOnce([])
      .mockResolvedValue(mockReport);
    const analyzeSpy = vi
      .spyOn(apiClient, "analyzeReproducibility")
      .mockResolvedValue(mockReport);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={qc}>
          <TooltipProvider>
            <ToastProvider>
              <ReproducibilityPage />
            </ToastProvider>
          </TooltipProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );

    const btn = await screen.findByRole("button", { name: /Analyze Corpus \(1\)/i });
    fireEvent.click(btn);

    await waitFor(() => expect(analyzeSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("85% • high rigor")).toBeInTheDocument();
    expect(screen.getByText("top_k=5")).toBeInTheDocument();
    expect(screen.getAllByText("Code Referenced").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Dataset Linked")).toBeInTheDocument();
    expect(screen.getByText("Random seed not reported")).toBeInTheDocument();
  });
});
