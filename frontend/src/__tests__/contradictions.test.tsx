import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ContradictionsPage } from "@/features/intelligence/ContradictionsPage";
import { apiClient } from "@/services/apiClient";

describe("Contradiction Detection", () => {
  it("runs cross-paper contradiction analysis and distinguishes true contradictions from setting variances", async () => {
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([
      {
        id: 1,
        title: "Paper A",
        authors: "Alice",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 4,
        chunk_count: 4,
        page_count: 5,
        file_name: "a.pdf",
        file_size_bytes: 500,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
      {
        id: 2,
        title: "Paper B",
        authors: "Bob",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 4,
        chunk_count: 4,
        page_count: 5,
        file_name: "b.pdf",
        file_size_bytes: 500,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
    ] as never);
    vi.spyOn(apiClient, "listContradictionAnalyses").mockResolvedValue([]);

    const analyzeSpy = vi.spyOn(apiClient, "analyzeContradictions").mockResolvedValue({
      id: 12,
      focus_topic: "Latency vs datasets",
      paper_ids: [1, 2],
      summary: "Detected 1 true contradiction and 1 condition variance.",
      true_contradictions_count: 1,
      conditional_differences_count: 1,
      created_at: "2026-11-27T00:00:00Z",
      citations: [
        {
          source_label: "S1",
          paper_id: 1,
          paper_title: "Paper A",
          authors: "Alice",
          page_number: 3,
          section_name: "Results",
          chunk_id: "c1",
          snippet: "18ms latency on BEIR CPU",
          rerank_score: 0.9,
          verified: true,
        },
      ],
      findings: [
        {
          topic: "CPU Rerank Latency",
          finding_type: "true_contradiction",
          is_true_contradiction: true,
          paper_a_id: 1,
          paper_a_title: "Paper A",
          paper_a_claim: "18ms overhead.",
          paper_a_conditions: "BEIR CPU top-10",
          paper_b_id: 2,
          paper_b_title: "Paper B",
          paper_b_claim: "260ms overhead.",
          paper_b_conditions: "BEIR CPU top-10",
          experimental_conditions_match: true,
          explanation: "Conditions match across both runs.",
          citations: [],
        },
        {
          topic: "Multilingual Score",
          finding_type: "dataset_or_setting_variance",
          is_true_contradiction: false,
          paper_a_id: 1,
          paper_a_title: "Paper A",
          paper_a_claim: "0.88 MRR",
          paper_a_conditions: "English BEIR",
          paper_b_id: 2,
          paper_b_title: "Paper B",
          paper_b_claim: "0.54 MRR",
          paper_b_conditions: "Multilingual set",
          experimental_conditions_match: false,
          explanation: "Different evaluation languages explain score difference.",
          citations: [],
        },
      ],
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={qc}>
          <TooltipProvider>
            <ToastProvider>
              <ContradictionsPage />
            </ToastProvider>
          </TooltipProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );

    const runBtn = await screen.findByRole("button", { name: /Analyze Corpus \(2\)/i });
    fireEvent.click(runBtn);

    await waitFor(() => expect(analyzeSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("CPU Rerank Latency")).toBeInTheDocument();
    expect(screen.getByText("True Contradiction")).toBeInTheDocument();
    expect(screen.getByText("Explained by Experimental Conditions")).toBeInTheDocument();
  });
});
