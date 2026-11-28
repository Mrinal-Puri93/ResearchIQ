import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AppLayout } from "@/components/layout/AppLayout";
import { ToastProvider } from "@/components/ui/toast";
import { AuthProvider } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";
import { apiClient } from "@/services/apiClient";

vi.spyOn(apiClient, "getHealth").mockResolvedValue({
  status: "ok",
  app_name: "ResearchIQ",
  version: "0.1.0",
  database: { connected: true, dialect: "postgresql" },
  readiness: {
    gemini_configured: true,
    gemini_model: "gemini-3.8-flash",
    qdrant_mode: "remote",
    qdrant_host: "qdrant:6333",
    neo4j_mode: "bolt",
    neo4j_uri: "bolt://neo4j:7687",
    embedding_model: "BAAI/bge-small-en-v1.5",
    reranker_model: "BAAI/bge-reranker-base",
  },
});

vi.spyOn(apiClient, "listPapers").mockResolvedValue([
  {
    id: 11,
    title: "Midnight RAG Systems",
    authors: "J. Smith",
    publication_year: 2025,
    file_name: "midnight.pdf",
    page_count: 10,
    chunk_count: 24,
    indexed_chunks_count: 24,
    status: "processed",
    embedding_status: "indexed",
    embedding_error: null,
    created_at: new Date().toISOString(),
  },
]);

describe("CommandPalette", () => {
  it("opens with Ctrl+K, filters commands and indexed papers, navigates with Enter, and closes on Escape", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <ThemeProvider>
        <AuthProvider>
          <ToastProvider>
            <QueryClientProvider client={queryClient}>
              <MemoryRouter initialEntries={["/"]}>
                <Routes>
                  <Route element={<AppLayout />}>
                    <Route path="/" element={<div>Dashboard View</div>} />
                    <Route path="/graph" element={<div>Knowledge Graph View</div>} />
                  </Route>
                </Routes>
              </MemoryRouter>
            </QueryClientProvider>
          </ToastProvider>
        </AuthProvider>
      </ThemeProvider>
    );

    expect(screen.queryByRole("dialog", { name: "Command palette" })).not.toBeInTheDocument();

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });

    const dialog = await screen.findByRole("dialog", { name: "Command palette" });
    expect(dialog).toBeInTheDocument();

    const searchInput = screen.getByRole("textbox", { name: "Command search" });
    fireEvent.change(searchInput, { target: { value: "Midnight RAG" } });

    await waitFor(() => {
      expect(screen.getByText("Midnight RAG Systems")).toBeInTheDocument();
    });

    fireEvent.change(searchInput, { target: { value: "Knowledge Graph" } });
    fireEvent.keyDown(dialog, { key: "Enter" });

    await waitFor(() => {
      expect(screen.getByText("Knowledge Graph View")).toBeInTheDocument();
    });

    // Reopen and verify Escape dismissal
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(await screen.findByRole("dialog", { name: "Command palette" })).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("dialog", { name: "Command palette" }), { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Command palette" })).not.toBeInTheDocument();
  });
});
