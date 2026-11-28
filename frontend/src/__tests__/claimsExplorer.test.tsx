import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ClaimsExplorerPage } from "@/features/intelligence/ClaimsExplorerPage";
import { apiClient } from "@/services/apiClient";

describe("Claim & Evidence Explorer", () => {
  it("extracts, filters, and renders supported, uncertain, and unsupported claims with evidence links", async () => {
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([
      {
        id: 1,
        title: "Hybrid Retrieval Study",
        authors: "Alice Zhang",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 8,
        chunk_count: 8,
        page_count: 6,
        file_name: "hybrid.pdf",
        file_size_bytes: 1200,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
    ] as never);

    const populatedResponse = {
      analyzed_paper_ids: [1],
      summary: { total: 3, supported: 1, uncertain: 1, unsupported: 1 },
      claims: [
        {
          id: 101,
          paper_id: 1,
          paper_title: "Hybrid Retrieval Study",
          authors: "Alice Zhang",
          publication_year: 2024,
          claim_text: "Hybrid BM25+BGE reaches MRR@10 of 0.89.",
          claim_type: "empirical" as const,
          support_status: "supported" as const,
          confidence_score: 0.91,
          rationale: "Verified against Results table.",
          page_number: 4,
          section_name: "Results",
          created_at: "2026-11-27T00:00:00Z",
          evidence_passages: [
            {
              chunk_id: "ch-1",
              paper_id: 1,
              paper_title: "Hybrid Retrieval Study",
              page_number: 4,
              section_name: "Results",
              snippet: "Achieved 0.89 MRR@10 across BEIR benchmarks.",
              rerank_score: 0.94,
              verified: true,
            },
          ],
        },
        {
          id: 102,
          paper_id: 1,
          paper_title: "Hybrid Retrieval Study",
          authors: "Alice Zhang",
          publication_year: 2024,
          claim_text: "Model generalizes to biomedical PDFs without retraining.",
          claim_type: "theoretical" as const,
          support_status: "uncertain" as const,
          confidence_score: 0.45,
          rationale: "Mentioned only as qualitative hypothesis.",
          page_number: 5,
          section_name: "Discussion",
          created_at: "2026-11-27T00:00:00Z",
          evidence_passages: [],
        },
        {
          id: 103,
          paper_id: 1,
          paper_title: "Hybrid Retrieval Study",
          authors: "Alice Zhang",
          publication_year: 2024,
          claim_text: "Zero latency overhead on all hardware.",
          claim_type: "empirical" as const,
          support_status: "unsupported" as const,
          confidence_score: 0.15,
          rationale: "No supporting passage verified.",
          page_number: null,
          section_name: null,
          created_at: "2026-11-27T00:00:00Z",
          evidence_passages: [],
        },
      ],
    };

    vi.spyOn(apiClient, "listClaims")
      .mockResolvedValueOnce({
        claims: [],
        summary: { total: 0, supported: 0, uncertain: 0, unsupported: 0 },
        analyzed_paper_ids: [],
      })
      .mockResolvedValue(populatedResponse);

    const extractSpy = vi.spyOn(apiClient, "extractClaims").mockResolvedValue(populatedResponse);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={qc}>
          <TooltipProvider>
            <ToastProvider>
              <ClaimsExplorerPage />
            </ToastProvider>
          </TooltipProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );

    const runBtn = await screen.findByRole("button", { name: /Analyze Corpus \(1\)/i });
    fireEvent.click(runBtn);

    await waitFor(() => expect(extractSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Hybrid BM25\+BGE reaches MRR@10 of 0.89\./i)).toBeInTheDocument();
    expect(screen.getByText(/Achieved 0.89 MRR@10 across BEIR benchmarks\./i)).toBeInTheDocument();

    // Filter to Unsupported only
    fireEvent.click(screen.getByRole("button", { name: /^unsupported$/i }));
    expect(screen.getByText(/Zero latency overhead on all hardware\./i)).toBeInTheDocument();
    expect(
      screen.queryByText(/Hybrid BM25\+BGE reaches MRR@10 of 0.89\./i)
    ).not.toBeInTheDocument();
  });
});
