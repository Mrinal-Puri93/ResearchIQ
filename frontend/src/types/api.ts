export interface DatabaseHealth {
  connected: boolean;
  dialect: string;
  error: string | null;
}

export interface ConfigReadiness {
  gemini_configured: boolean;
  gemini_model: string;
  embedding_model: string;
  reranker_model: string;
  qdrant_mode: string;
  qdrant_host: string;
  neo4j_mode: string;
  neo4j_uri: string;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  database: DatabaseHealth;
  readiness: ConfigReadiness;
}

export interface UserResponse {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserResponse;
}

export interface RecentPaperSummary {
  id: number;
  title: string;
  authors: string | null;
  publication_year: number | null;
  status: string;
  embedding_status: string;
  page_count: number | null;
  created_at: string;
}

export interface RecentQuerySummary {
  id: number;
  query_text: string;
  mode: string;
  latency_ms: number | null;
  created_at: string;
}

export interface ActivityDayPoint {
  date: string;
  day: string;
  uploads: number;
  queries: number;
}

export interface DashboardSummaryResponse {
  database_connected: boolean;
  total_papers: number;
  processed_papers: number;
  pending_papers: number;
  indexed_papers: number;
  indexed_chunks: number;
  total_queries: number;
  total_agent_runs: number;
  activity_series: ActivityDayPoint[];
  recent_uploads: RecentPaperSummary[];
  recent_queries: RecentQuerySummary[];
}

export interface PaperSection {
  id: number;
  section_name: string;
  section_order: number;
  page_start: number | null;
  page_end: number | null;
  char_count: number;
  content_preview: string | null;
}

export interface DocumentChunk {
  id: number;
  paper_id: number;
  chunk_id: string;
  chunk_index: number;
  page_number: number;
  section_name: string;
  content: string;
  char_count: number;
  token_count: number;
  qdrant_point_id: string | null;
  embedding_model: string | null;
  is_indexed: boolean;
  metadata_json: Record<string, unknown> | null;
}

export interface PaperProcessingStatus {
  id: number;
  stage: string;
  status: string;
  progress_percent: number;
  message: string | null;
  created_at: string;
}

export interface PaperListItem {
  id: number;
  title: string;
  authors: string | null;
  publication_year: number | null;
  doi: string | null;
  keywords: string[] | null;
  file_name: string;
  file_size_bytes: number;
  page_count: number | null;
  extraction_engine: string | null;
  status: string;
  embedding_status: string;
  embedding_model: string | null;
  indexed_chunks_count: number;
  embedding_error: string | null;
  chunk_count: number;
  section_count: number;
  created_at: string;
}

export interface PaperDetail {
  id: number;
  title: string;
  authors: string | null;
  abstract: string | null;
  publication_year: number | null;
  venue: string | null;
  doi: string | null;
  keywords: string[] | null;
  references: string[] | null;
  file_name: string;
  file_hash: string;
  file_size_bytes: number;
  page_count: number | null;
  extraction_engine: string | null;
  status: string;
  error_message: string | null;
  embedding_status: string;
  embedding_model: string | null;
  indexed_chunks_count: number;
  embedding_error: string | null;
  created_at: string;
  updated_at: string;
  sections: PaperSection[];
  chunks: DocumentChunk[];
  processing_events: PaperProcessingStatus[];
}

export interface PaperChunkPage {
  paper_id: number;
  total_chunks: number;
  items: DocumentChunk[];
}

export interface EmbeddingIndexResponse {
  paper_id: number;
  embedding_status: string;
  embedding_model: string;
  total_chunks: number;
  newly_embedded: number;
  skipped_unchanged: number;
  indexed_chunks_count: number;
  error: string | null;
}

export interface EmbeddingStatusOverview {
  embedding_model: string;
  qdrant_mode: string;
  qdrant_collection: string;
  qdrant_connected: boolean;
  collection_exists: boolean;
  vector_dimension: number | null;
  points_count: number;
  total_papers: number;
  indexed_papers: number;
  total_chunks: number;
  indexed_chunks: number;
  error: string | null;
}

export interface SemanticSearchHit {
  score: number;
  paper_id: number;
  chunk_id: string;
  page_number: number;
  section_name: string;
  paper_title: string;
  content: string;
}

export interface SemanticSearchResponse {
  query: string;
  embedding_model: string;
  total_hits: number;
  hits: SemanticSearchHit[];
}

export interface RetrievedEvidenceItem {
  chunk_id: string;
  paper_id: number;
  paper_title: string;
  authors: string | null;
  page_number: number;
  section_name: string;
  content: string;
  vector_score: number | null;
  bm25_score: number | null;
  rrf_score: number;
  rerank_score: number | null;
}

export interface CitationItem {
  source_label: string;
  paper_id: number;
  paper_title: string;
  authors: string | null;
  page_number: number;
  section_name: string;
  chunk_id: string;
  snippet: string;
  rerank_score: number | null;
  verified: boolean;
}

export interface PipelineTrace {
  original_query: string;
  preprocessed_query: string;
  rewritten_query: string;
  vector_hits_count: number;
  bm25_hits_count: number;
  fused_candidates_count: number;
  reranked_count: number;
  model_used: string | null;
  unverified_citations_stripped: string[];
  latency_ms: number;
}

export interface RAGQueryResponse {
  conversation_id: number;
  message_id: number;
  answer: string;
  insufficient_evidence: boolean;
  citations: CitationItem[];
  evidence: RetrievedEvidenceItem[];
  trace: PipelineTrace;
}

export interface ResearchMessage {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  content: string;
  insufficient_evidence: boolean;
  citations_json: CitationItem[] | null;
  evidence_json: RetrievedEvidenceItem[] | null;
  pipeline_trace_json: PipelineTrace | null;
  latency_ms: number | null;
  created_at: string;
}

export interface ConversationSummary {
  id: number;
  title: string;
  paper_ids_json: number[] | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ResearchMessage[];
}

export interface PaperComparisonEntry {
  paper_id: number;
  paper_title: string;
  authors: string | null;
  publication_year: number | null;
  objectives: string;
  methodology: string;
  algorithms: string[];
  datasets: string[];
  evaluation_metrics: string[];
  results: string;
  limitations: string;
  citations: CitationItem[];
  dimension_citations?: Record<string, CitationItem[]>;
}

export interface ComparisonMatrixRow {
  dimension: string;
  values_by_paper: Record<string, string>;
  citations_by_paper?: Record<string, CitationItem[]>;
}

export interface PaperComparisonResult {
  papers: PaperComparisonEntry[];
  comparison_matrix: ComparisonMatrixRow[];
  cross_paper_synthesis: string;
  citations: CitationItem[];
}

export interface TopicThemeGroup {
  theme_name: string;
  description: string;
  paper_ids: number[];
  paper_titles: string[];
  key_findings: string;
  citations: CitationItem[];
}

export interface LiteratureReviewResult {
  topic: string;
  executive_summary: string;
  topic_groups: TopicThemeGroup[];
  approach_comparison: string;
  research_evolution: string;
  full_review_markdown: string;
  citations: CitationItem[];
}

export interface ExplicitLimitationCluster {
  cluster_theme: string;
  description: string;
  supporting_paper_ids: number[];
  citations: CitationItem[];
}

export interface ObservedPatternItem {
  pattern_title: string;
  pattern_type: "underexplored_combination" | "conflicting_finding" | "methodological_concentration";
  description: string;
  supporting_paper_ids: number[];
  citations: CitationItem[];
}

export interface HypotheticalOpportunityItem {
  opportunity_title: string;
  rationale: string;
  grounded_in_limitation_themes: string[];
  proposed_direction: string;
  corpus_scoped_caveat: string;
  citations: CitationItem[];
}

export interface ResearchGapResult {
  scope_disclaimer: string;
  explicit_limitations: ExplicitLimitationCluster[];
  observed_cross_paper_patterns: ObservedPatternItem[];
  hypothetical_opportunities: HypotheticalOpportunityItem[];
  citations: CitationItem[];
}

export interface ResearchQAResult {
  answer: string;
  insufficient_evidence: boolean;
  citations: CitationItem[];
}

export interface AgentWorkflowResponse {
  run_id: number;
  task_type: string;
  routed_agent: string;
  routing_reason: string;
  status: string;
  paper_ids: number[];
  latency_ms: number;
  qa_result: ResearchQAResult | null;
  comparison_result: PaperComparisonResult | null;
  literature_review_result: LiteratureReviewResult | null;
  research_gap_result: ResearchGapResult | null;
  citations: CitationItem[];
  evidence: RetrievedEvidenceItem[];
}

export interface AgentRunSummary {
  id: number;
  task_type: string;
  routed_agent: string;
  query: string;
  paper_ids_json: number[];
  status: string;
  result_json: Record<string, unknown> | null;
  latency_ms: number | null;
  created_at: string;
}

export type ClaimType = "empirical" | "methodological" | "theoretical" | "limitation";
export type ClaimSupportStatus = "supported" | "uncertain" | "unsupported";

export interface ClaimEvidencePassage {
  chunk_id: string;
  paper_id: number;
  paper_title: string;
  page_number: number;
  section_name: string;
  snippet: string;
  rerank_score: number | null;
  verified: boolean;
}

export interface PaperClaimItem {
  id: number;
  paper_id: number;
  paper_title: string;
  authors: string | null;
  publication_year: number | null;
  claim_text: string;
  claim_type: ClaimType;
  support_status: ClaimSupportStatus;
  confidence_score: number;
  rationale: string;
  page_number: number | null;
  section_name: string | null;
  evidence_passages: ClaimEvidencePassage[];
  created_at: string;
}

export interface ClaimsExplorerResponse {
  claims: PaperClaimItem[];
  summary: {
    total: number;
    supported: number;
    uncertain: number;
    unsupported: number;
  };
  analyzed_paper_ids: number[];
}

export type ContradictionFindingType =
  | "true_contradiction"
  | "methodological_difference"
  | "dataset_or_setting_variance";

export interface ContradictionFindingItem {
  topic: string;
  finding_type: ContradictionFindingType;
  is_true_contradiction: boolean;
  paper_a_id: number;
  paper_a_title: string;
  paper_a_claim: string;
  paper_a_conditions: string;
  paper_b_id: number;
  paper_b_title: string;
  paper_b_claim: string;
  paper_b_conditions: string;
  experimental_conditions_match: boolean;
  explanation: string;
  citations: CitationItem[];
}

export interface ContradictionAnalysisResponse {
  id: number;
  focus_topic: string | null;
  paper_ids: number[];
  summary: string;
  true_contradictions_count: number;
  conditional_differences_count: number;
  findings: ContradictionFindingItem[];
  citations: CitationItem[];
  created_at: string;
}

export type TopicTrendType = "emerging" | "growing" | "established";

export interface TimelinePaperItem {
  paper_id: number;
  title: string;
  authors: string | null;
  publication_year: number | null;
  venue: string | null;
  doi: string | null;
  status: string;
  graph_node_id: string;
  graph_degree: number;
  incoming_links: number;
  importance_score: number;
  is_landmark: boolean;
  topics: string[];
  algorithms: string[];
  datasets: string[];
}

export interface TimelineYearBucket {
  year: number | null;
  label: string;
  paper_count: number;
  topics: string[];
  algorithms: string[];
  papers: TimelinePaperItem[];
}

export interface EmergingTopicItem {
  topic: string;
  trend: TopicTrendType;
  paper_count: number;
  first_year: number | null;
  latest_year: number | null;
  recent_share: number;
  paper_ids: number[];
  graph_node_id: string | null;
}

export interface TimelineChartPoint {
  year_label: string;
  papers_count: number;
  topics_count: number;
  methods_count: number;
}

export interface ResearchTimelineResponse {
  total_papers: number;
  dated_papers_count: number;
  undated_papers_count: number;
  min_year: number | null;
  max_year: number | null;
  year_groups: TimelineYearBucket[];
  key_papers: TimelinePaperItem[];
  emerging_topics: EmergingTopicItem[];
  yearly_series: TimelineChartPoint[];
}

export type ReproducibilityLevel = "high" | "moderate" | "low";

export interface ReproducibilityReportItem {
  id: number;
  paper_id: number;
  paper_title: string;
  authors: string | null;
  publication_year: number | null;
  reproducibility_score: number;
  reproducibility_level: ReproducibilityLevel;
  datasets: string[];
  model_configs: string[];
  hyperparameters: string[];
  metrics: string[];
  experimental_settings: string[];
  missing_details: string[];
  code_available: boolean;
  code_reference: string | null;
  dataset_links_referenced: boolean;
  dataset_reference: string | null;
  summary: string;
  citations: CitationItem[];
  created_at: string;
}

export type CollectionColor = "violet" | "emerald" | "blue" | "amber";
export type BookmarkType = "paper" | "passage";
export type ReadingStatus = "to_read" | "reading" | "completed";

export interface WorkspacePaperRef {
  paper_id: number;
  title: string;
  authors: string | null;
  publication_year: number | null;
  page_count: number | null;
}

export interface WorkspaceCollectionItem {
  id: number;
  name: string;
  description: string | null;
  color: string;
  paper_ids: number[];
  papers: WorkspacePaperRef[];
  created_at: string;
  updated_at: string;
}

export interface WorkspaceBookmarkItem {
  id: number;
  paper_id: number;
  paper_title: string;
  authors: string | null;
  publication_year: number | null;
  bookmark_type: BookmarkType;
  chunk_id: string | null;
  page_number: number | null;
  section_name: string | null;
  passage_text: string | null;
  label: string | null;
  created_at: string;
}

export interface WorkspaceNoteItem {
  id: number;
  paper_id: number | null;
  paper_title: string | null;
  page_number: number | null;
  title: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface ReadingProgressItem {
  id: number;
  paper_id: number;
  paper_title: string;
  authors: string | null;
  publication_year: number | null;
  status: ReadingStatus;
  current_page: number;
  total_pages: number | null;
  progress_percent: number;
  updated_at: string;
}

export interface WorkspaceOverviewResponse {
  collections: WorkspaceCollectionItem[];
  bookmarks: WorkspaceBookmarkItem[];
  notes: WorkspaceNoteItem[];
  reading_progress: ReadingProgressItem[];
}

export type ArchitectureMode = "vector_only" | "hybrid" | "hybrid_reranked";

export interface BenchmarkCaseInput {
  case_id: string;
  question: string;
  ground_truth_answer: string;
  expected_paper_id?: number | null;
  expected_paper_title?: string | null;
  expected_pages: number[];
  expected_section?: string | null;
  expected_keywords: string[];
}

export interface RetrievalMetrics {
  recall_at_k: number;
  precision_at_k: number;
  mrr: number;
  avg_retrieval_latency_ms: number;
  p95_retrieval_latency_ms: number;
}

export interface CitationMetrics {
  citation_correctness: number;
  evidence_coverage: number;
  page_reference_accuracy: number;
  evaluation_mode: "llm_grounded" | "retrieval_provenance";
}

export interface RAGASMetrics {
  faithfulness: number | null;
  answer_relevancy: number | null;
  context_precision: number | null;
  context_recall: number | null;
  status: string;
  error: string | null;
}

export interface EvaluationCaseTrace {
  case_id: string;
  question: string;
  retrieved_count: number;
  relevant_found_count: number;
  first_relevant_rank: number | null;
  recall_at_k: number;
  precision_at_k: number;
  reciprocal_rank: number;
  retrieval_latency_ms: number;
  total_latency_ms: number;
  citation_correctness: number;
  evidence_coverage: number;
  page_reference_accuracy: number;
  top_hit_title: string | null;
  top_hit_page: number | null;
  generated_answer_preview: string | null;
}

export interface ArchitectureBenchmarkResult {
  architecture: ArchitectureMode;
  label: string;
  retrieval: RetrievalMetrics;
  citation: CitationMetrics;
  ragas: RAGASMetrics;
  avg_response_latency_ms: number;
  case_traces: EvaluationCaseTrace[];
}

export interface EvaluationRunResponse {
  id: number;
  name: string;
  top_k: number;
  total_cases: number;
  architectures: ArchitectureMode[];
  ragas_status: string;
  results: ArchitectureBenchmarkResult[];
  notes: string | null;
  created_at: string;
}

export interface EvaluationHistoryItem {
  id: number;
  name: string;
  top_k: number;
  total_cases: number;
  architectures_json: string[];
  ragas_status: string;
  results_json: ArchitectureBenchmarkResult[];
  notes: string | null;
  created_at: string;
}

export type EntityLabel =
  | "Paper"
  | "Author"
  | "Algorithm"
  | "Dataset"
  | "ResearchTopic"
  | "Methodology"
  | "Limitation";

export interface GraphNode {
  node_id: string;
  label: EntityLabel;
  name: string;
  canonical_key: string;
  paper_id: number | null;
  properties: Record<string, unknown>;
}

export interface GraphEdge {
  source_id: string;
  target_id: string;
  relation_type: string;
  properties: Record<string, unknown>;
}

export interface GraphStatusResponse {
  mode: string;
  connected: boolean;
  total_nodes: number;
  total_edges: number;
  node_counts_by_label: Record<string, number>;
  error: string | null;
}

export interface GraphExtractResponse {
  paper_id: number;
  paper_title: string;
  nodes_upserted: number;
  edges_upserted: number;
  entity_counts_by_label: Record<string, number>;
  linked_paper_ids: number[];
}

export interface GraphViewResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface GraphNeighborPaper {
  paper_id: number;
  title: string;
  relation_type: string;
  publication_year: number | null;
}

export interface GraphNodeDetailResponse {
  node: GraphNode;
  connected_papers: GraphNeighborPaper[];
  neighbors: GraphNode[];
  edges: GraphEdge[];
}

export interface SharedEntityItem {
  node_id: string;
  label: EntityLabel;
  name: string;
  paper_ids: number[];
  paper_titles: string[];
}

export interface GraphPathSummary {
  source_name: string;
  relation_type: string;
  target_name: string;
  target_label: string;
}

export interface GraphRAGResponse {
  query: string;
  answer: string;
  insufficient_evidence: boolean;
  matched_entities: GraphNode[];
  graph_paths: GraphPathSummary[];
  graph_discovered_paper_ids: number[];
  citations: CitationItem[];
  evidence: RetrievedEvidenceItem[];
}
