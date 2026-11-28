import React, { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, FileText, Upload, X } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton, SecondaryButton } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import { ApiError, apiClient } from "@/services/apiClient";
import type { PaperDetail } from "@/types/api";

interface UploadPaperModalProps {
  open: boolean;
  onClose: () => void;
  onUploaded: (paper: PaperDetail) => void;
}

const MAX_SIZE_BYTES = 50 * 1024 * 1024;

export function UploadPaperModal({ open, onClose, onUploaded }: UploadPaperModalProps) {
  const { toast } = useToast();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [useDocling, setUseDocling] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [duplicatePaperId, setDuplicatePaperId] = useState<number | null>(null);

  useEffect(() => {
    if (!open || uploading) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, open, uploading]);

  if (!open) return null;

  const validateAndSelectFile = (file: File | undefined) => {
    setErrorMessage(null);
    setDuplicatePaperId(null);
    if (!file) return;

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErrorMessage("Only PDF (.pdf) files are accepted.");
      return;
    }
    if (file.size === 0) {
      setErrorMessage("The selected PDF file is empty.");
      return;
    }
    if (file.size > MAX_SIZE_BYTES) {
      setErrorMessage("File exceeds the 50 MB upload size limit.");
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    validateAndSelectFile(e.dataTransfer.files?.[0]);
  };

  const handleSubmit = async () => {
    if (!selectedFile || uploading) return;
    setUploading(true);
    setProgress(5);
    setErrorMessage(null);
    setDuplicatePaperId(null);

    try {
      const paper = await apiClient.uploadPaper(selectedFile, useDocling, (pct) => {
        setProgress(pct);
      });
      toast({
        title: "Paper ingested",
        description: `${paper.title} (${paper.page_count ?? 0} pages, ${paper.chunks.length} chunks)`,
        variant: "success",
      });
      setSelectedFile(null);
      setProgress(0);
      onUploaded(paper);
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
        const dupId = err.details?.existing_paper_id;
        if (typeof dupId === "number") {
          setDuplicatePaperId(dupId);
        }
      } else {
        setErrorMessage("Unexpected error while uploading PDF.");
      }
      toast({
        title: "Upload failed",
        description: err instanceof Error ? err.message : "Could not process PDF",
        variant: "error",
      });
    } finally {
      setUploading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm dark:bg-black/75"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
    >
      <div className="rq-glass-card w-full max-w-lg p-6 text-card-foreground shadow-2xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="upload-modal-title" className="text-lg font-semibold">
              Upload Research Paper
            </h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Validates PDF structure, checks duplicates, extracts metadata, and creates section-aware chunks.
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={onClose}
            disabled={uploading}
            aria-label="Close upload modal"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          onClick={() => !uploading && inputRef.current?.click()}
          className={cn(
            "mt-5 flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors",
            dragActive
              ? "border-primary bg-primary/5"
              : "border-border hover:border-primary/50 hover:bg-muted/30"
          )}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,application/pdf"
            className="hidden"
            onChange={(e) => validateAndSelectFile(e.target.files?.[0])}
          />
          <div className="mb-3 rounded-full bg-primary/10 p-3 text-primary">
            <Upload className="h-5 w-5" />
          </div>
          {selectedFile ? (
            <div className="space-y-1">
              <div className="flex items-center justify-center gap-2 text-sm font-medium">
                <FileText className="h-4 w-4 text-primary" />
                <span className="max-w-xs truncate">{selectedFile.name}</span>
              </div>
              <p className="text-xs text-muted-foreground">
                {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB • Ready for ingestion
              </p>
            </div>
          ) : (
            <div className="space-y-1">
              <p className="text-sm font-medium">
                Drag and drop an academic PDF here, or click to browse
              </p>
              <p className="text-xs text-muted-foreground">PDF only • Max 50 MB</p>
            </div>
          )}
        </div>

        <label className="mt-4 flex cursor-pointer items-center justify-between rounded-lg border p-3 text-xs">
          <div>
            <span className="font-medium text-foreground">
              Prefer Docling advanced layout parsing
            </span>
            <p className="text-muted-foreground">
              Falls back cleanly to PyMuPDF if Docling is unavailable.
            </p>
          </div>
          <input
            type="checkbox"
            checked={useDocling}
            onChange={(e) => setUseDocling(e.target.checked)}
            disabled={uploading}
            className="h-4 w-4 accent-primary"
          />
        </label>

        {uploading && (
          <div className="mt-4 space-y-2 rounded-lg border bg-muted/40 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium">
                {progress < 95
                  ? "Uploading PDF…"
                  : "Extracting text, sections, metadata & chunks…"}
              </span>
              <Badge variant="secondary">{progress}%</Badge>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-secondary">
              <div
                className="h-full bg-primary transition-all duration-200"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}

        {errorMessage && (
          <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <div className="flex-1">
              <p className="font-medium">{errorMessage}</p>
              {duplicatePaperId && (
                <Link
                  to={`/papers/${duplicatePaperId}`}
                  onClick={onClose}
                  className="mt-1 inline-block font-semibold underline"
                >
                  View existing paper (#{duplicatePaperId})
                </Link>
              )}
            </div>
          </div>
        )}

        <div className="mt-6 flex items-center justify-end gap-2">
          <SecondaryButton onClick={onClose} disabled={uploading}>
            Cancel
          </SecondaryButton>
          <PrimaryButton onClick={handleSubmit} disabled={!selectedFile || uploading}>
            {uploading ? (
              "Processing…"
            ) : (
              <>
                <CheckCircle2 className="h-4 w-4" />
                Ingest Paper
              </>
            )}
          </PrimaryButton>
        </div>
      </div>
    </div>
  );
}
