import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AssistantPage } from "@/features/assistant/AssistantPage";
import { apiClient } from "@/services/apiClient";

describe("AssistantPage chat workflow", () => {
  it("submits a research question and streams answer with clickable citations", async () => {
    vi.spyOn(apiClient, "listConversations").mockResolvedValue([]);
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([
      {
        id: 1,
        title: "Retrieval Augmented Generation Survey",
        authors: "A. Author",
        publication_year: 2025,
        doi: null,
        keywords: null,
        file_name: "rag.pdf",
        file_size_bytes: 1024,
        page_count: 6,
        extraction_engine: "pymupdf",
        status: "processed",
        embedding_status: "indexed",
        embedding_model: "BAAI/bge-base-en-v1.5",
        indexed_chunks_count: 4,
        embedding_error: null,
        chunk_count: 4,
        section_count: 2,
        created_at: new Date().toISOString(),
      },
    ]);

    const streamSpy = vi
      .spyOn(apiClient, "streamRagQuery")
      .mockImplementation(async (_payload, handlers) => {
        handlers.onStage?.({ stage: "retrieving", label: "Retrieving evidence" });
        handlers.onToken?.("Hybrid retrieval improves recall [S1].");
        handlers.onDone?.({
          conversation_id: 10,
          message_id: 20,
          answer: "Hybrid retrieval improves recall [S1].",
          insufficient_evidence: false,
          citations: [
            {
              source_label: "S1",
              paper_id: 1,
              paper_title: "Retrieval Augmented Generation Survey",
              authors: "A. Author",
              page_number: 3,
              section_name: "Results",
              chunk_id: "1:3",
              snippet: "Hybrid retrieval improves recall.",
              rerank_score: 0.89,
              verified: true,
            },
          ],
          evidence: [],
          trace: {
            original_query: "How does hybrid retrieval perform?",
            preprocessed_query: "how does hybrid retrieval perform?",
            rewritten_query: "hybrid retrieval performance",
            vector_hits_count: 4,
            bm25_hits_count: 4,
            fused_candidates_count: 4,
            reranked_count: 2,
            model_used: "gemini-3.8-flash",
            unverified_citations_stripped: [],
            latency_ms: 120,
          },
        });
      });

    vi.spyOn(apiClient, "getConversation").mockResolvedValue({
      id: 10,
      title: "Hybrid Retrieval",
      paper_ids_json: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      messages: [
        {
          id: 19,
          conversation_id: 10,
          role: "user",
          content: "How does hybrid retrieval perform?",
          insufficient_evidence: false,
          citations_json: null,
          evidence_json: null,
          pipeline_trace_json: null,
          latency_ms: null,
          created_at: new Date().toISOString(),
        },
        {
          id: 20,
          conversation_id: 10,
          role: "assistant",
          content: "Hybrid retrieval improves recall [S1].",
          insufficient_evidence: false,
          citations_json: [
            {
              source_label: "S1",
              paper_id: 1,
              paper_title: "Retrieval Augmented Generation Survey",
              authors: "A. Author",
              page_number: 3,
              section_name: "Results",
              chunk_id: "1:3",
              snippet: "Hybrid retrieval improves recall.",
              rerank_score: 0.89,
              verified: true,
            },
          ],
          evidence_json: [],
          pipeline_trace_json: null,
          latency_ms: 120,
          created_at: new Date().toISOString(),
        },
      ],
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ToastProvider>
            <AssistantPage />
          </ToastProvider>
        </MemoryRouter>
      </QueryClientProvider>
    );

    const input = await screen.findByPlaceholderText(/Ask a research question/i);
    fireEvent.change(input, { target: { value: "How does hybrid retrieval perform?" } });
    fireEvent.click(screen.getByRole("button", { name: /Ask/i }));

    await waitFor(() => {
      expect(streamSpy).toHaveBeenCalledTimes(1);
    });

    const citLinks = await screen.findAllByRole("link", { name: /\[S1\]/ });
    expect(citLinks[0]).toHaveAttribute("href", "/papers/1?page=3");
  });

  it("retains question and conversation state on SSE error, stops loading, and retries cleanly", async () => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, "listConversations").mockResolvedValue([
      {
        id: 10,
        title: "Existing Session",
        paper_ids_json: [],
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ]);
    vi.spyOn(apiClient, "getConversation").mockResolvedValue({
      id: 10,
      title: "Existing Session",
      paper_ids_json: [],
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      messages: [
        {
          id: 1,
          conversation_id: 10,
          role: "user",
          content: "Earlier question",
          insufficient_evidence: false,
          citations_json: null,
          evidence_json: null,
          pipeline_trace_json: null,
          latency_ms: null,
          created_at: new Date().toISOString(),
        },
      ],
    });
    vi.spyOn(apiClient, "listPapers").mockResolvedValue([]);

    let callNum = 0;
    const streamSpy = vi
      .spyOn(apiClient, "streamRagQuery")
      .mockImplementation(async (_payload, handlers) => {
        callNum += 1;
        if (callNum === 1) {
          handlers.onStage?.({ stage: "generating", label: "Synthesizing..." });
          handlers.onError?.(
            "The AI model is temporarily unavailable. Your paper data and indexed documents are safe. Please retry in a moment.",
            "llm_temporarily_unavailable"
          );
          return;
        }
        handlers.onToken?.("Recovered fallback answer [S1].");
        handlers.onDone?.({
          conversation_id: 10,
          message_id: 22,
          answer: "Recovered fallback answer [S1].",
          insufficient_evidence: false,
          citations: [],
          evidence: [],
          trace: {
            original_query: "Follow-up query?",
            preprocessed_query: "Follow-up query?",
            rewritten_query: "Follow-up query?",
            vector_hits_count: 2,
            bm25_hits_count: 1,
            fused_candidates_count: 2,
            reranked_count: 1,
            model_used: "gemini-3.5-flash-lite",
            unverified_citations_stripped: [],
            latency_ms: 95,
          },
        });
      });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <TooltipProvider>
            <ToastProvider>
              <AssistantPage />
            </ToastProvider>
          </TooltipProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );

    fireEvent.click(await screen.findByRole("button", { name: "Existing Session" }));
    expect(await screen.findByText("Earlier question")).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/Ask a research question across selected papers/i);
    fireEvent.change(input, { target: { value: "Follow-up query?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/The AI model is temporarily unavailable/i);
    expect(screen.queryByLabelText("Assistant typing")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
    expect((input as HTMLInputElement).value).toBe("Follow-up query?");
    expect(screen.getByText("Earlier question")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));
    await waitFor(() => expect(streamSpy).toHaveBeenCalledTimes(2));
    expect(streamSpy.mock.calls[1][0]).toMatchObject({
      query: "Follow-up query?",
      conversation_id: 10,
    });
  });
});
