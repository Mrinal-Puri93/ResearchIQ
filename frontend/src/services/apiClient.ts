import type {
  AgentRunSummary,
  AgentWorkflowResponse,
  ArchitectureMode,
  BenchmarkCaseInput,
  ClaimsExplorerResponse,
  ContradictionAnalysisResponse,
  ConversationDetail,
  ConversationSummary,
  DashboardSummaryResponse,
  EmbeddingIndexResponse,
  EmbeddingStatusOverview,
  EntityLabel,
  EvaluationHistoryItem,
  EvaluationRunResponse,
  GraphExtractResponse,
  GraphNodeDetailResponse,
  GraphRAGResponse,
  GraphStatusResponse,
  GraphViewResponse,
  HealthResponse,
  PaperChunkPage,
  PaperDetail,
  PaperListItem,
  RAGQueryResponse,
  ReadingProgressItem,
  ReadingStatus,
  ReproducibilityReportItem,
  ResearchTimelineResponse,
  RetrievedEvidenceItem,
  SemanticSearchResponse,
  SharedEntityItem,
  TokenResponse,
  UserResponse,
  WorkspaceBookmarkItem,
  WorkspaceCollectionItem,
  WorkspaceNoteItem,
  WorkspaceOverviewResponse,
} from "@/types/api";

const DEFAULT_API_BASE_URL = import.meta.env.PROD
  ? "https://researchiq-05md.onrender.com/api/v1"
  : "http://localhost:8000/api/v1";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") || DEFAULT_API_BASE_URL;

export const AUTH_TOKEN_KEY = "researchiq-auth-token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined" || typeof window.localStorage?.getItem !== "function") {
    return null;
  }
  return window.localStorage.getItem(AUTH_TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined" || typeof window.localStorage?.setItem !== "function") {
    return;
  }
  if (token) {
    window.localStorage.setItem(AUTH_TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(AUTH_TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  code: string;
  details?: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "api_error",
    details?: Record<string, unknown>
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function authHeader(): Record<string, string> {
  const token = getStoredToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...authHeader(),
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code = "http_error";
    let details: Record<string, unknown> | undefined;
    try {
      const body = await response.json();
      if (body?.error?.message) {
        message = body.error.message;
        code = body.error.code ?? code;
        details = body.error.details;
      }
    } catch {
      // Ignore JSON parsing failure for non-JSON error responses
    }
    throw new ApiError(message, response.status, code, details);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function uploadPaperWithProgress(
  file: File,
  useDocling: boolean,
  onProgress: (percent: number) => void
): Promise<PaperDetail> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/papers/upload`);
    const token = getStoredToken();
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        const pct = Math.min(95, Math.round((event.loaded / event.total) * 95));
        onProgress(pct);
      }
    };

    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText || "{}");
        if (xhr.status >= 200 && xhr.status < 300) {
          onProgress(100);
          resolve(parsed as PaperDetail);
          return;
        }
        const err = parsed?.error;
        reject(
          new ApiError(
            err?.message || `Upload failed (${xhr.status})`,
            xhr.status,
            err?.code || "upload_error",
            err?.details
          )
        );
      } catch {
        reject(new ApiError(`Upload failed (${xhr.status})`, xhr.status, "upload_error"));
      }
    };

    xhr.onerror = () => {
      reject(new ApiError("Network error while uploading PDF", 0, "network_error"));
    };

    const formData = new FormData();
    formData.append("file", file);
    formData.append("use_docling", String(useDocling));
    xhr.send(formData);
  });
}

export const apiClient = {
  baseUrl: API_BASE_URL,
  getHealth: () => request<HealthResponse>("/health"),
  register: (payload: { email: string; full_name: string; password: string }) =>
    request<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMe: () => request<UserResponse>("/auth/me"),
  getDashboardSummary: () => request<DashboardSummaryResponse>("/dashboard/summary"),
  listPapers: (params?: { search?: string; status?: string }) => {
    const query = new URLSearchParams();
    if (params?.search?.trim()) query.set("search", params.search.trim());
    if (params?.status && params.status !== "all") query.set("status", params.status);
    const qs = query.toString();
    return request<PaperListItem[]>(`/papers${qs ? `?${qs}` : ""}`);
  },
  getPaperDetail: (paperId: number) => request<PaperDetail>(`/papers/${paperId}`),
  getPaperChunks: (
    paperId: number,
    params?: { section_name?: string; page_number?: number }
  ) => {
    const query = new URLSearchParams();
    if (params?.section_name) query.set("section_name", params.section_name);
    if (params?.page_number) query.set("page_number", String(params.page_number));
    const qs = query.toString();
    return request<PaperChunkPage>(`/papers/${paperId}/chunks${qs ? `?${qs}` : ""}`);
  },
  getPaperPdfUrl: (paperId: number) => `${API_BASE_URL}/papers/${paperId}/pdf`,
  fetchPaperPdfBlobUrl: async (paperId: number): Promise<string> => {
    const response = await fetch(`${API_BASE_URL}/papers/${paperId}/pdf`, {
      headers: { ...authHeader() },
    });
    if (!response.ok) {
      throw new ApiError(`Failed to load PDF preview (${response.status})`, response.status);
    }
    const blob = await response.blob();
    return URL.createObjectURL(blob);
  },
  deletePaper: (paperId: number) =>
    request<void>(`/papers/${paperId}`, { method: "DELETE" }),
  reprocessPaper: (paperId: number, force = true) =>
    request<EmbeddingIndexResponse>(`/papers/${paperId}/reprocess?force=${force}`, {
      method: "POST",
    }),
  getEmbeddingStatus: () => request<EmbeddingStatusOverview>("/embeddings/status"),
  indexPaperEmbeddings: (paperId: number, force = false) =>
    request<EmbeddingIndexResponse>(`/embeddings/papers/${paperId}/index?force=${force}`, {
      method: "POST",
    }),
  deletePaperVectors: (paperId: number) =>
    request<void>(`/embeddings/papers/${paperId}`, { method: "DELETE" }),
  semanticSearch: (payload: {
    query: string;
    paper_ids?: number[];
    section_name?: string;
    limit?: number;
  }) =>
    request<SemanticSearchResponse>("/embeddings/search", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listConversations: () => request<ConversationSummary[]>("/rag/conversations"),
  getConversation: (conversationId: number) =>
    request<ConversationDetail>(`/rag/conversations/${conversationId}`),
  deleteConversation: (conversationId: number) =>
    request<void>(`/rag/conversations/${conversationId}`, { method: "DELETE" }),
  askRagQuery: (payload: {
    query: string;
    conversation_id?: number | null;
    paper_ids?: number[] | null;
  }) =>
    request<RAGQueryResponse>("/rag/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  streamRagQuery: async (
    payload: {
      query: string;
      conversation_id?: number | null;
      paper_ids?: number[] | null;
    },
    handlers: {
      onStage?: (stage: { stage: string; label: string }) => void;
      onEvidence?: (data: {
        rewritten_query: string;
        vector_hits_count: number;
        bm25_hits_count: number;
        fused_candidates_count: number;
        evidence: RetrievedEvidenceItem[];
      }) => void;
      onToken?: (text: string) => void;
      onDone?: (result: RAGQueryResponse) => void;
      onError?: (message: string, errorCode?: string) => void;
    }
  ) => {
    const response = await fetch(`${API_BASE_URL}/rag/query/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeader() },
      body: JSON.stringify(payload),
    });
    if (!response.ok || !response.body) {
      let message = `Streaming failed (${response.status})`;
      try {
        const errBody = await response.json();
        message = errBody?.error?.message || errBody?.detail || message;
      } catch {
        // Keep status-based fallback message when body is not JSON.
      }
      throw new ApiError(message, response.status);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let receivedDone = false;
    let receivedError = false;

    const processFrame = (frame: string) => {
      const lines = frame.split(/\r?\n/);
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of lines) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
      }
      const dataLine = dataLines.join("\n").trim();
      if (!dataLine) return;
      const parsed = JSON.parse(dataLine);
      if (eventName === "stage") handlers.onStage?.(parsed);
      else if (eventName === "evidence") handlers.onEvidence?.(parsed);
      else if (eventName === "token") handlers.onToken?.(parsed.text ?? "");
      else if (eventName === "done") {
        receivedDone = true;
        handlers.onDone?.(parsed as RAGQueryResponse);
      } else if (eventName === "error") {
        receivedError = true;
        handlers.onError?.(
          parsed.message ??
            "The AI model is temporarily unavailable. Your paper data and indexed documents are safe. Please retry in a moment.",
          parsed.error_code
        );
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        if (frame.trim()) processFrame(frame);
      }
    }

    if (buffer.trim()) {
      processFrame(buffer);
    }

    if (!receivedDone && !receivedError) {
      handlers.onError?.(
        "The AI model stream ended unexpectedly. Your paper data and indexed documents are safe. Please retry in a moment.",
        "stream_interrupted"
      );
    }
  },
  comparePapers: (payload: { paper_ids: number[]; focus_question?: string }) =>
    request<AgentWorkflowResponse>("/agents/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  exportComparisonMatrix: async (runId: number, format: "csv" | "pdf"): Promise<Blob> => {
    const response = await fetch(
      `${API_BASE_URL}/agents/compare/${runId}/export?format=${format}`,
      { headers: authHeader() }
    );
    if (!response.ok) {
      throw new ApiError(`Export failed (${response.status})`, response.status);
    }
    return response.blob();
  },
  generateLiteratureReview: (payload: { topic: string; paper_ids?: number[] }) =>
    request<AgentWorkflowResponse>("/agents/literature-review", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  analyzeResearchGaps: (payload: { paper_ids?: number[]; focus_topic?: string }) =>
    request<AgentWorkflowResponse>("/agents/research-gaps", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runAgentWorkflow: (payload: {
    query: string;
    task_type?: "auto" | "qa" | "compare" | "literature_review" | "research_gaps";
    paper_ids?: number[];
    topic?: string;
  }) =>
    request<AgentWorkflowResponse>("/agents/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAgentRuns: (routedAgent?: string) => {
    const qs = routedAgent ? `?routed_agent=${encodeURIComponent(routedAgent)}` : "";
    return request<AgentRunSummary[]>(`/agents/runs${qs}`);
  },
  listClaims: (params?: { paper_id?: number; support_status?: string }) => {
    const query = new URLSearchParams();
    if (params?.paper_id !== undefined) query.set("paper_id", String(params.paper_id));
    if (params?.support_status) query.set("support_status", params.support_status);
    const qs = query.toString();
    return request<ClaimsExplorerResponse>(`/intelligence/claims${qs ? `?${qs}` : ""}`);
  },
  extractClaims: (payload: { paper_ids?: number[]; focus_query?: string }) =>
    request<ClaimsExplorerResponse>("/intelligence/claims/extract", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  analyzeContradictions: (payload: { paper_ids?: number[]; focus_topic?: string }) =>
    request<ContradictionAnalysisResponse>("/intelligence/contradictions/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listContradictionAnalyses: () =>
    request<ContradictionAnalysisResponse[]>("/intelligence/contradictions"),
  getResearchTimeline: (params?: { topic?: string; year_from?: number; year_to?: number }) => {
    const query = new URLSearchParams();
    if (params?.topic?.trim()) query.set("topic", params.topic.trim());
    if (params?.year_from !== undefined) query.set("year_from", String(params.year_from));
    if (params?.year_to !== undefined) query.set("year_to", String(params.year_to));
    const qs = query.toString();
    return request<ResearchTimelineResponse>(`/intelligence/timeline${qs ? `?${qs}` : ""}`);
  },
  analyzeReproducibility: (payload: { paper_ids?: number[] }) =>
    request<ReproducibilityReportItem[]>("/intelligence/reproducibility/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listReproducibilityReports: (paperId?: number) => {
    const qs = paperId !== undefined ? `?paper_id=${paperId}` : "";
    return request<ReproducibilityReportItem[]>(`/intelligence/reproducibility${qs}`);
  },
  getWorkspaceOverview: () => request<WorkspaceOverviewResponse>("/workspace/overview"),
  createCollection: (payload: { name: string; description?: string; color?: string }) =>
    request<WorkspaceCollectionItem>("/workspace/collections", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCollection: (collectionId: number) =>
    request<void>(`/workspace/collections/${collectionId}`, { method: "DELETE" }),
  addPaperToCollection: (collectionId: number, paperId: number) =>
    request<WorkspaceCollectionItem>(`/workspace/collections/${collectionId}/papers`, {
      method: "POST",
      body: JSON.stringify({ paper_id: paperId }),
    }),
  removePaperFromCollection: (collectionId: number, paperId: number) =>
    request<WorkspaceCollectionItem>(`/workspace/collections/${collectionId}/papers/${paperId}`, {
      method: "DELETE",
    }),
  createBookmark: (payload: {
    paper_id: number;
    bookmark_type?: "paper" | "passage";
    chunk_id?: string;
    page_number?: number;
    section_name?: string;
    passage_text?: string;
    label?: string;
  }) =>
    request<WorkspaceBookmarkItem>("/workspace/bookmarks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteBookmark: (bookmarkId: number) =>
    request<void>(`/workspace/bookmarks/${bookmarkId}`, { method: "DELETE" }),
  createNote: (payload: {
    paper_id?: number | null;
    page_number?: number | null;
    title: string;
    content: string;
  }) =>
    request<WorkspaceNoteItem>("/workspace/notes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateNote: (noteId: number, payload: { title?: string; content?: string; page_number?: number }) =>
    request<WorkspaceNoteItem>(`/workspace/notes/${noteId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteNote: (noteId: number) =>
    request<void>(`/workspace/notes/${noteId}`, { method: "DELETE" }),
  updateReadingProgress: (
    paperId: number,
    payload: { status: ReadingStatus; current_page?: number; total_pages?: number; progress_percent?: number }
  ) =>
    request<ReadingProgressItem>(`/workspace/reading-progress/${paperId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getGraphStatus: () => request<GraphStatusResponse>("/graph/status"),
  extractPaperGraph: (paperId: number) =>
    request<GraphExtractResponse>(`/graph/extract/${paperId}`, { method: "POST" }),
  extractAllPapersGraph: () =>
    request<GraphExtractResponse[]>("/graph/extract-all", { method: "POST" }),
  exploreGraph: (params?: { label?: EntityLabel | ""; search?: string }) => {
    const query = new URLSearchParams();
    if (params?.label) query.set("label", params.label);
    if (params?.search?.trim()) query.set("search", params.search.trim());
    const qs = query.toString();
    return request<GraphViewResponse>(`/graph/explore${qs ? `?${qs}` : ""}`);
  },
  getGraphNodeDetail: (nodeId: string) =>
    request<GraphNodeDetailResponse>(`/graph/node/${encodeURIComponent(nodeId)}`),
  getSharedEntities: (label: EntityLabel) =>
    request<SharedEntityItem[]>(`/graph/shared?label=${encodeURIComponent(label)}`),
  runGraphRAG: (payload: { query: string; paper_ids?: number[]; rerank_top_k?: number }) =>
    request<GraphRAGResponse>("/graph/rag", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDefaultBenchmarkDataset: () =>
    request<BenchmarkCaseInput[]>("/evaluation/default-dataset"),
  runEvaluation: (payload: {
    name: string;
    architectures: ArchitectureMode[];
    top_k: number;
    run_ragas: boolean;
    cases?: BenchmarkCaseInput[];
  }) =>
    request<EvaluationRunResponse>("/evaluation/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listEvaluationRuns: () => request<EvaluationHistoryItem[]>("/evaluation/runs"),
  getEvaluationRun: (runId: number) =>
    request<EvaluationRunResponse>(`/evaluation/runs/${runId}`),
  deleteEvaluationRun: (runId: number) =>
    request<void>(`/evaluation/runs/${runId}`, { method: "DELETE" }),
  uploadPaper: uploadPaperWithProgress,
};
