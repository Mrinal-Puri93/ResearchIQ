import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import { UploadPaperModal } from "@/features/papers/UploadPaperModal";
import { apiClient } from "@/services/apiClient";
import type { PaperDetail } from "@/types/api";

describe("UploadPaperModal workflow", () => {
  it("rejects non-PDF files on selection", () => {
    render(
      <MemoryRouter>
        <ToastProvider>
          <UploadPaperModal open={true} onClose={vi.fn()} onUploaded={vi.fn()} />
        </ToastProvider>
      </MemoryRouter>
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const txtFile = new File(["plain text"], "notes.txt", { type: "text/plain" });
    fireEvent.change(fileInput, { target: { files: [txtFile] } });

    expect(screen.getByText("Only PDF (.pdf) files are accepted.")).toBeInTheDocument();
  });

  it("uploads valid PDF and triggers onUploaded callback", async () => {
    const fakePaper: PaperDetail = {
      id: 9,
      title: "Neural Graph RAG",
      authors: "J. Doe",
      abstract: "Abstract",
      publication_year: 2025,
      venue: null,
      doi: "10.1000/test",
      keywords: ["RAG"],
      references: null,
      file_name: "paper.pdf",
      file_hash: "abc123",
      file_size_bytes: 2048,
      page_count: 5,
      extraction_engine: "pymupdf",
      status: "processed",
      error_message: null,
      embedding_status: "indexed",
      embedding_model: "BAAI/bge-base-en-v1.5",
      indexed_chunks_count: 8,
      embedding_error: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      sections: [],
      chunks: [],
      processing_events: [],
    };

    const uploadSpy = vi.spyOn(apiClient, "uploadPaper").mockResolvedValue(fakePaper);
    const onUploaded = vi.fn();
    const onClose = vi.fn();

    render(
      <MemoryRouter>
        <ToastProvider>
          <UploadPaperModal open={true} onClose={onClose} onUploaded={onUploaded} />
        </ToastProvider>
      </MemoryRouter>
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const pdfFile = new File(["%PDF-1.7 test content"], "paper.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    fireEvent.click(screen.getByRole("button", { name: /Ingest Paper/i }));

    await waitFor(() => {
      expect(uploadSpy).toHaveBeenCalledWith(pdfFile, false, expect.any(Function));
      expect(onUploaded).toHaveBeenCalledWith(fakePaper);
      expect(onClose).toHaveBeenCalled();
    });
  });
});
