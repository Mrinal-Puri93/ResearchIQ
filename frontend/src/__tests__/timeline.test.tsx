import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@/components/ui/tooltip";
import { TimelinePage } from "@/features/intelligence/TimelinePage";
import { ThemeProvider } from "@/lib/theme";
import { apiClient } from "@/services/apiClient";

describe("Research Timeline", () => {
  it("renders publication-year buckets, landmark papers, and emerging topics linked to Knowledge Graph", async () => {
    vi.spyOn(apiClient, "getResearchTimeline").mockResolvedValue({
      total_papers: 2,
      dated_papers_count: 2,
      undated_papers_count: 0,
      min_year: 2022,
      max_year: 2025,
      yearly_series: [
        { year_label: "2022", papers_count: 1, topics_count: 1, methods_count: 1 },
        { year_label: "2025", papers_count: 1, topics_count: 2, methods_count: 2 },
      ],
      emerging_topics: [
        {
          topic: "Hybrid RAG",
          trend: "emerging",
          paper_count: 1,
          first_year: 2025,
          latest_year: 2025,
          recent_share: 1.0,
          paper_ids: [2],
          graph_node_id: "researchtopic__hybrid_rag",
        },
      ],
      key_papers: [
        {
          paper_id: 2,
          title: "Hybrid RAG Reranking 2025",
          authors: "Elena Novak",
          publication_year: 2025,
          venue: "ACL",
          doi: null,
          status: "processed",
          graph_node_id: "paper__2",
          graph_degree: 6,
          incoming_links: 1,
          importance_score: 14.0,
          is_landmark: true,
          topics: ["Hybrid RAG"],
          algorithms: ["BM25", "BGE-Reranker"],
          datasets: ["BEIR"],
        },
      ],
      year_groups: [
        {
          year: 2022,
          label: "2022",
          paper_count: 1,
          topics: ["Dense Retrieval"],
          algorithms: ["DPR"],
          papers: [
            {
              paper_id: 1,
              title: "Dense Passage Foundation",
              authors: "Alice Zhang",
              publication_year: 2022,
              venue: "EMNLP",
              doi: null,
              status: "processed",
              graph_node_id: "paper__1",
              graph_degree: 4,
              incoming_links: 1,
              importance_score: 11.0,
              is_landmark: true,
              topics: ["Dense Retrieval"],
              algorithms: ["DPR"],
              datasets: ["Natural Questions"],
            },
          ],
        },
        {
          year: 2025,
          label: "2025",
          paper_count: 1,
          topics: ["Hybrid RAG"],
          algorithms: ["BM25"],
          papers: [
            {
              paper_id: 2,
              title: "Hybrid RAG Reranking 2025",
              authors: "Elena Novak",
              publication_year: 2025,
              venue: "ACL",
              doi: null,
              status: "processed",
              graph_node_id: "paper__2",
              graph_degree: 6,
              incoming_links: 1,
              importance_score: 14.0,
              is_landmark: true,
              topics: ["Hybrid RAG"],
              algorithms: ["BM25", "BGE-Reranker"],
              datasets: ["BEIR"],
            },
          ],
        },
      ],
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <ThemeProvider>
        <MemoryRouter>
          <QueryClientProvider client={qc}>
            <TooltipProvider>
              <TimelinePage />
            </TooltipProvider>
          </QueryClientProvider>
        </MemoryRouter>
      </ThemeProvider>
    );

    expect(await screen.findByText("Dense Passage Foundation")).toBeInTheDocument();
    expect(screen.getAllByText("Hybrid RAG Reranking 2025").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("2022–2025")).toBeInTheDocument();
    expect(screen.getByText("emerging")).toBeInTheDocument();
  });
});
