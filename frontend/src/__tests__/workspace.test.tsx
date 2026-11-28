import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { WorkspacePage } from "@/features/workspace/WorkspacePage";
import { apiClient } from "@/services/apiClient";

describe("Personal Research Workspace", () => {
  it("manages bookmarks, personal notes, collections, and reading progress", async () => {
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([
      {
        id: 1,
        title: "Workspace Foundation Paper",
        authors: "Alice Zhang",
        publication_year: 2024,
        status: "processed",
        embedding_status: "indexed",
        indexed_chunks_count: 8,
        chunk_count: 8,
        page_count: 6,
        file_name: "ws.pdf",
        file_size_bytes: 900,
        graph_status: "completed",
        created_at: "2026-11-26T00:00:00Z",
      },
    ] as never);

    vi.spyOn(apiClient, "getWorkspaceOverview").mockResolvedValue({
      collections: [
        {
          id: 1,
          name: "Core Retrieval",
          description: "Key papers",
          color: "violet",
          paper_ids: [1],
          papers: [
            {
              paper_id: 1,
              title: "Workspace Foundation Paper",
              authors: "Alice Zhang",
              publication_year: 2024,
              page_count: 6,
            },
          ],
          created_at: "2026-11-27T00:00:00Z",
          updated_at: "2026-11-27T00:00:00Z",
        },
      ],
      bookmarks: [
        {
          id: 10,
          paper_id: 1,
          paper_title: "Workspace Foundation Paper",
          authors: "Alice Zhang",
          publication_year: 2024,
          bookmark_type: "passage",
          chunk_id: "ch-1",
          page_number: 3,
          section_name: "Methodology",
          passage_text: "Saved passage snippet.",
          label: null,
          created_at: "2026-11-27T00:00:00Z",
        },
      ],
      notes: [
        {
          id: 20,
          paper_id: 1,
          paper_title: "Workspace Foundation Paper",
          page_number: 3,
          title: "Initial note",
          content: "Check latency trade-offs.",
          created_at: "2026-11-27T00:00:00Z",
          updated_at: "2026-11-27T00:00:00Z",
        },
      ],
      reading_progress: [
        {
          id: 30,
          paper_id: 1,
          paper_title: "Workspace Foundation Paper",
          authors: "Alice Zhang",
          publication_year: 2024,
          status: "completed",
          current_page: 6,
          total_pages: 6,
          progress_percent: 100,
          updated_at: "2026-11-27T00:00:00Z",
        },
      ],
    });

    const createNoteSpy = vi.spyOn(apiClient, "createNote").mockResolvedValue({
      id: 21,
      paper_id: 1,
      paper_title: "Workspace Foundation Paper",
      page_number: 2,
      title: "New note",
      content: "Important result",
      created_at: "2026-11-27T00:00:00Z",
      updated_at: "2026-11-27T00:00:00Z",
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={qc}>
          <TooltipProvider>
            <ToastProvider>
              <WorkspacePage />
            </ToastProvider>
          </TooltipProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Saved passage snippet.")).toBeInTheDocument();

    // Notes tab
    fireEvent.click(screen.getByRole("button", { name: /Notes \(1\)/i }));
    expect(screen.getByText("Initial note")).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("Note title…"), { target: { value: "New note" } });
    fireEvent.change(screen.getByPlaceholderText(/Capture synthesis observations/i), {
      target: { value: "Important result" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save Note/i }));
    await waitFor(() => expect(createNoteSpy).toHaveBeenCalledTimes(1));

    // Collections tab
    fireEvent.click(screen.getByRole("button", { name: /Collections \(1\)/i }));
    expect(screen.getByText("Core Retrieval")).toBeInTheDocument();

    // Reading Progress tab
    fireEvent.click(screen.getByRole("button", { name: /Reading Progress \(1\)/i }));
    expect(screen.getByText("100%")).toBeInTheDocument();
  });
});
