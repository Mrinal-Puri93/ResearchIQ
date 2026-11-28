import re
from dataclasses import dataclass

from app.models.paper import Paper
from app.rag.gemini_client import GeminiClient
from app.schemas.graph import (
    EntityLabel,
    GraphEdge,
    GraphNode,
    _LLMGraphExtractionPayload,
)

GENERIC_STOPWORDS = frozenset(
    {
        "none",
        "n/a",
        "na",
        "unknown",
        "various",
        "multiple",
        "other",
        "paper",
        "method",
        "dataset",
        "algorithm",
        "model",
        "study",
        "approach",
    }
)

GRAPH_EXTRACTION_SYSTEM_INSTRUCTION = """You are ResearchIQ's Knowledge Graph Entity Extractor.
Extract structured scholarly entities and relationships ONLY from the provided paper metadata,
sections, and references.

Extract:
- authors: individual author names (clean strings, no affiliations)
- algorithms: named models, retrieval algorithms, fusion/reranking methods (e.g., BM25, RRF)
- datasets: named benchmarks or datasets (e.g., BEIR, WikiEval, Natural Questions)
- topics: concise research domains/topics (e.g., Hybrid Retrieval, Knowledge Graphs, RAG Evaluation)
- methodologies: structured approaches (e.g., Section-Aware Chunking, Cross-Encoder Reranking)
- limitations: concise limitation phrases explicitly stated in the paper
- related_papers: citations or extensions matching titles of other candidate papers listed below.

Never invent entities not grounded in the paper text. Respond with valid JSON."""


@dataclass
class ValidatedPaperGraph:
    paper_node: GraphNode
    entity_nodes: list[GraphNode]
    edges: list[GraphEdge]
    linked_paper_ids: list[int]


def canonicalize_entity_key(label: EntityLabel, name: str) -> str:
    """Create a normalized key for deduplicating entities across papers."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    return f"{label.lower()}:{cleaned}"


def make_node_id(label: EntityLabel, canonical_key: str, user_id: int | None = None) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", canonical_key).strip("_")
    prefix = f"u{user_id}__" if user_id is not None else ""
    return f"{prefix}{label.lower()}__{slug[:72]}"


def make_paper_node_id(paper_id: int) -> str:
    return f"paper__{paper_id}"


def _is_valid_entity_name(name: str) -> bool:
    stripped = " ".join(name.strip().split())
    if len(stripped) < 2 or len(stripped) > 160:
        return False
    if stripped.lower() in GENERIC_STOPWORDS:
        return False
    return True


def _normalize_title_tokens(title: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", title.lower()) if len(t) > 2}


def validate_extracted_graph(
    paper: Paper,
    payload: _LLMGraphExtractionPayload,
    existing_papers: list[Paper],
) -> ValidatedPaperGraph:
    """Validate, clean, and deduplicate LLM-extracted entities and cross-paper links."""
    paper_node = GraphNode(
        node_id=make_paper_node_id(paper.id),
        label="Paper",
        name=paper.title,
        canonical_key=f"paper:{paper.id}",
        paper_id=paper.id,
        properties={
            "paper_id": paper.id,
            "user_id": paper.user_id,
            "publication_year": paper.publication_year,
            "doi": paper.doi,
        },
    )

    dedup_nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_entity_and_edge(
        label: EntityLabel,
        raw_name: str,
        relation_type: str,
        description: str | None = None,
    ) -> None:
        cleaned_name = " ".join(raw_name.strip().split())
        if not _is_valid_entity_name(cleaned_name):
            return
        canon = canonicalize_entity_key(label, cleaned_name)
        node_id = make_node_id(label, canon, user_id=paper.user_id)
        if node_id not in dedup_nodes:
            props: dict[str, object] = {"user_id": paper.user_id}
            if description and description.strip():
                props["description"] = description.strip()[:300]
            dedup_nodes[node_id] = GraphNode(
                node_id=node_id,
                label=label,
                name=cleaned_name,
                canonical_key=canon,
                properties=props,
            )
        edge_key = (paper_node.node_id, node_id, relation_type)
        if edge_key not in seen_edges:
            seen_edges.add(edge_key)
            edges.append(
                GraphEdge(
                    source_id=paper_node.node_id,
                    target_id=node_id,
                    relation_type=relation_type,  # type: ignore[arg-type]
                )
            )

    # Combine LLM authors with parsed Paper.authors metadata cleanly
    raw_authors = list(payload.authors)
    if paper.authors:
        raw_authors.extend(
            part.strip() for part in re.split(r"[,;]", paper.authors) if part.strip()
        )
    for author_name in raw_authors:
        add_entity_and_edge("Author", author_name, "AUTHORED_BY")

    for item in payload.algorithms:
        add_entity_and_edge("Algorithm", item.name, "USES_ALGORITHM", item.description)
    for item in payload.datasets:
        add_entity_and_edge("Dataset", item.name, "USES_DATASET", item.description)
    for item in payload.topics:
        add_entity_and_edge("ResearchTopic", item.name, "BELONGS_TO_TOPIC", item.description)
    for item in payload.methodologies:
        add_entity_and_edge("Methodology", item.name, "USES_METHODOLOGY", item.description)
    for item in payload.limitations:
        add_entity_and_edge("Limitation", item.name, "IDENTIFIES_LIMITATION", item.description)

    # Connect CITES / EXTENDS only to real existing workspace papers (never fabricated nodes)
    linked_paper_ids: list[int] = []
    other_papers = [p for p in existing_papers if p.id != paper.id]
    for rel in payload.related_papers:
        rel_tokens = _normalize_title_tokens(rel.target_title)
        if not rel_tokens:
            continue
        best_match: Paper | None = None
        best_overlap = 0.0
        for candidate in other_papers:
            cand_tokens = _normalize_title_tokens(candidate.title)
            if not cand_tokens:
                continue
            overlap = len(rel_tokens & cand_tokens) / max(1, min(len(rel_tokens), len(cand_tokens)))
            if overlap >= 0.55 and overlap > best_overlap:
                best_overlap = overlap
                best_match = candidate
        if best_match is not None:
            target_id = make_paper_node_id(best_match.id)
            edge_key = (paper_node.node_id, target_id, rel.relation_type)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                edges.append(
                    GraphEdge(
                        source_id=paper_node.node_id,
                        target_id=target_id,
                        relation_type=rel.relation_type,
                        properties={"reason": rel.reason} if rel.reason else {},
                    )
                )
                if best_match.id not in linked_paper_ids:
                    linked_paper_ids.append(best_match.id)

    # Auto-link CITES when a reference string matches another workspace paper's title
    if paper.references:
        ref_blob = " ".join(paper.references).lower()
        for candidate in other_papers:
            title_clean = " ".join(re.findall(r"[a-z0-9]+", candidate.title.lower()))
            if len(title_clean) >= 15 and title_clean in re.sub(r"[^a-z0-9]+", " ", ref_blob):
                target_id = make_paper_node_id(candidate.id)
                edge_key = (paper_node.node_id, target_id, "CITES")
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append(
                        GraphEdge(
                            source_id=paper_node.node_id,
                            target_id=target_id,
                            relation_type="CITES",
                            properties={"matched_from": "references"},
                        )
                    )
                    if candidate.id not in linked_paper_ids:
                        linked_paper_ids.append(candidate.id)

    return ValidatedPaperGraph(
        paper_node=paper_node,
        entity_nodes=list(dedup_nodes.values()),
        edges=edges,
        linked_paper_ids=linked_paper_ids,
    )


def extract_paper_graph_entities(
    paper: Paper,
    section_snippets: list[str],
    existing_papers: list[Paper],
    llm_client: GeminiClient,
) -> ValidatedPaperGraph:
    """Invoke Gemini structured extraction and validate resulting entities & links."""
    other_titles = [f"- {p.title}" for p in existing_papers if p.id != paper.id]
    refs_text = "\n".join((paper.references or [])[:15])
    prompt = (
        f"Target Paper:\nTitle: {paper.title}\nAuthors: {paper.authors or 'Unknown'}\n"
        f"Year: {paper.publication_year or 'N/A'}\nKeywords: {', '.join(paper.keywords or [])}\n"
        f"Abstract: {paper.abstract or 'N/A'}\n\n"
        f"Key Paper Content:\n" + "\n\n".join(section_snippets) + "\n\n"
        f"References:\n{refs_text or 'None listed'}\n\n"
        f"Other Papers in Workspace (for CITES / EXTENDS matching):\n"
        + ("\n".join(other_titles) if other_titles else "None")
    )
    raw_payload = llm_client.generate_structured(
        system_instruction=GRAPH_EXTRACTION_SYSTEM_INSTRUCTION,
        user_prompt=prompt,
        response_schema=_LLMGraphExtractionPayload,
    )
    return validate_extracted_graph(
        paper=paper,
        payload=raw_payload,
        existing_papers=existing_papers,
    )
