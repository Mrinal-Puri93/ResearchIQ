import json
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Protocol

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.knowledge_graph.extractor import ValidatedPaperGraph
from app.schemas.graph import (
    EntityLabel,
    GraphEdge,
    GraphNeighborPaper,
    GraphNode,
    GraphNodeDetailResponse,
    GraphPathSummary,
    GraphStatusResponse,
    GraphViewResponse,
    SharedEntityItem,
)

logger = get_logger(__name__)

VALID_ENTITY_LABELS: tuple[EntityLabel, ...] = (
    "Paper",
    "Author",
    "Algorithm",
    "Dataset",
    "ResearchTopic",
    "Methodology",
    "Limitation",
)


class GraphStoreError(AppError):
    """Raised when Neo4j or the graph backend is unreachable or fails."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="graph_store_error",
        )


class GraphStoreProtocol(Protocol):
    mode: str

    def upsert_paper_graph(self, validated: ValidatedPaperGraph) -> tuple[int, int]: ...
    def delete_paper(self, paper_id: int) -> None: ...
    def get_status(self, user_id: int) -> GraphStatusResponse: ...
    def get_graph_view(
        self,
        user_id: int,
        label_filter: EntityLabel | None = None,
        search: str | None = None,
    ) -> GraphViewResponse: ...
    def get_node_detail(self, user_id: int, node_id: str) -> GraphNodeDetailResponse | None: ...
    def search_entities(
        self,
        user_id: int,
        query: str,
        limit: int = 8,
    ) -> tuple[list[GraphNode], list[GraphPathSummary], list[int]]: ...
    def find_shared_entities(
        self,
        user_id: int,
        label: EntityLabel,
    ) -> list[SharedEntityItem]: ...


class Neo4jGraphStore:
    """Production Neo4j Bolt driver store using idempotent MERGE Cypher queries."""

    mode = "server"

    def __init__(self, uri: str, user: str, password: str) -> None:
        from neo4j import GraphDatabase

        self.uri = uri
        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        self._constraints_initialized = False

    def _ensure_constraints(self, session) -> None:
        if self._constraints_initialized:
            return
        for label in VALID_ENTITY_LABELS:
            session.run(
                f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.node_id IS UNIQUE"
            )
        self._constraints_initialized = True

    def upsert_paper_graph(self, validated: ValidatedPaperGraph) -> tuple[int, int]:
        p = validated.paper_node
        try:
            with self._driver.session() as session:
                self._ensure_constraints(session)
                session.run(
                    """
                    MERGE (p:Paper {node_id: $node_id})
                    SET p.name = $name,
                        p.canonical_key = $canonical_key,
                        p.paper_id = $paper_id,
                        p.user_id = $user_id,
                        p.publication_year = $publication_year,
                        p.doi = $doi
                    """,
                    node_id=p.node_id,
                    name=p.name,
                    canonical_key=p.canonical_key,
                    paper_id=p.paper_id,
                    user_id=p.properties.get("user_id"),
                    publication_year=p.properties.get("publication_year"),
                    doi=p.properties.get("doi"),
                )

                for entity in validated.entity_nodes:
                    session.run(
                        f"""
                        MERGE (e:{entity.label} {{node_id: $node_id}})
                        SET e.name = $name,
                            e.canonical_key = $canonical_key,
                            e.user_id = $user_id,
                            e.description = coalesce($description, e.description)
                        """,
                        node_id=entity.node_id,
                        name=entity.name,
                        canonical_key=entity.canonical_key,
                        user_id=entity.properties.get("user_id"),
                        description=entity.properties.get("description"),
                    )

                for edge in validated.edges:
                    session.run(
                        f"""
                        MATCH (a {{node_id: $source_id}}), (b {{node_id: $target_id}})
                        MERGE (a)-[r:{edge.relation_type}]->(b)
                        """,
                        source_id=edge.source_id,
                        target_id=edge.target_id,
                    )

            return 1 + len(validated.entity_nodes), len(validated.edges)
        except Exception as exc:
            logger.warning("neo4j_upsert_failed", error=str(exc))
            raise GraphStoreError(f"Neo4j operation failed: {exc}") from exc

    def delete_paper(self, paper_id: int) -> None:
        try:
            with self._driver.session() as session:
                session.run(
                    """
                    MATCH (p:Paper {paper_id: $paper_id})
                    OPTIONAL MATCH (p)-[r]->(e)
                    WHERE NOT e:Paper
                    DETACH DELETE p
                    WITH collect(DISTINCT e) AS candidates
                    UNWIND candidates AS ent
                    WITH ent WHERE ent IS NOT NULL AND NOT (ent)<--()
                    DELETE ent
                    """,
                    paper_id=paper_id,
                )
        except Exception as exc:
            logger.warning("neo4j_delete_failed", paper_id=paper_id, error=str(exc))
            raise GraphStoreError(f"Neo4j delete failed: {exc}") from exc

    def get_status(self, user_id: int) -> GraphStatusResponse:
        try:
            self._driver.verify_connectivity()
            with self._driver.session() as session:
                node_rows = session.run(
                    """
                    MATCH (n) WHERE n.user_id = $user_id
                    RETURN head(labels(n)) AS label, count(n) AS cnt
                    """,
                    user_id=user_id,
                )
                counts = {row["label"]: int(row["cnt"]) for row in node_rows if row["label"]}
                edge_cnt = session.run(
                    """
                    MATCH (a)-[r]->(b)
                    WHERE a.user_id = $user_id
                    RETURN count(r) AS cnt
                    """,
                    user_id=user_id,
                ).single()["cnt"]
                return GraphStatusResponse(
                    mode=self.mode,
                    connected=True,
                    total_nodes=sum(counts.values()),
                    total_edges=int(edge_cnt),
                    node_counts_by_label=counts,
                )
        except Exception as exc:
            return GraphStatusResponse(
                mode=self.mode,
                connected=False,
                total_nodes=0,
                total_edges=0,
                error=str(exc),
            )

    def get_graph_view(
        self,
        user_id: int,
        label_filter: EntityLabel | None = None,
        search: str | None = None,
    ) -> GraphViewResponse:
        try:
            with self._driver.session() as session:
                records = session.run(
                    """
                    MATCH (p:Paper {user_id: $user_id})-[r]->(t)
                    WHERE t.user_id = $user_id
                    RETURN p, type(r) AS rel, t
                    """,
                    user_id=user_id,
                )
                nodes_map: dict[str, GraphNode] = {}
                edges: list[GraphEdge] = []
                for rec in records:
                    p_node = rec["p"]
                    t_node = rec["t"]
                    t_label = next(iter(t_node.labels), "ResearchTopic")
                    if label_filter and t_label != label_filter and label_filter != "Paper":
                        continue
                    if search and search.strip():
                        q = search.strip().lower()
                        if q not in p_node["name"].lower() and q not in t_node["name"].lower():
                            continue
                    p_id = p_node["node_id"]
                    t_id = t_node["node_id"]
                    nodes_map[p_id] = GraphNode(
                        node_id=p_id,
                        label="Paper",
                        name=p_node["name"],
                        canonical_key=p_node.get("canonical_key", p_id),
                        paper_id=p_node.get("paper_id"),
                    )
                    nodes_map[t_id] = GraphNode(
                        node_id=t_id,
                        label=t_label,  # type: ignore[arg-type]
                        name=t_node["name"],
                        canonical_key=t_node.get("canonical_key", t_id),
                        paper_id=t_node.get("paper_id"),
                    )
                    edges.append(
                        GraphEdge(
                            source_id=p_id,
                            target_id=t_id,
                            relation_type=rec["rel"],
                        )
                    )
                return GraphViewResponse(nodes=list(nodes_map.values()), edges=edges)
        except Exception as exc:
            raise GraphStoreError(f"Neo4j graph view failed: {exc}") from exc

    def get_node_detail(self, user_id: int, node_id: str) -> GraphNodeDetailResponse | None:
        try:
            with self._driver.session() as session:
                center_rec = session.run(
                    "MATCH (n {node_id: $node_id, user_id: $user_id}) RETURN n, labels(n) AS lbls",
                    node_id=node_id,
                    user_id=user_id,
                ).single()
                if not center_rec:
                    return None
                c = center_rec["n"]
                c_label = center_rec["lbls"][0]
                center = GraphNode(
                    node_id=c["node_id"],
                    label=c_label,
                    name=c["name"],
                    canonical_key=c.get("canonical_key", c["node_id"]),
                    paper_id=c.get("paper_id"),
                )
                rels = session.run(
                    """
                    MATCH (n {node_id: $node_id})-[r]-(m)
                    WHERE m.user_id = $user_id
                    RETURN startNode(r).node_id AS src, endNode(r).node_id AS dst,
                           type(r) AS rel, m, labels(m) AS lbls
                    """,
                    node_id=node_id,
                    user_id=user_id,
                )
                neighbors: list[GraphNode] = []
                connected_papers: list[GraphNeighborPaper] = []
                edges: list[GraphEdge] = []
                for rec in rels:
                    m = rec["m"]
                    m_lbl = rec["lbls"][0]
                    neighbors.append(
                        GraphNode(
                            node_id=m["node_id"],
                            label=m_lbl,
                            name=m["name"],
                            canonical_key=m.get("canonical_key", m["node_id"]),
                            paper_id=m.get("paper_id"),
                        )
                    )
                    edges.append(
                        GraphEdge(
                            source_id=rec["src"],
                            target_id=rec["dst"],
                            relation_type=rec["rel"],
                        )
                    )
                    if m_lbl == "Paper" and m.get("paper_id") is not None:
                        connected_papers.append(
                            GraphNeighborPaper(
                                paper_id=int(m["paper_id"]),
                                title=m["name"],
                                relation_type=rec["rel"],
                                publication_year=m.get("publication_year"),
                            )
                        )
                return GraphNodeDetailResponse(
                    node=center,
                    connected_papers=connected_papers,
                    neighbors=neighbors,
                    edges=edges,
                )
        except Exception as exc:
            raise GraphStoreError(f"Neo4j node detail query failed: {exc}") from exc

    def search_entities(
        self,
        user_id: int,
        query: str,
        limit: int = 8,
    ) -> tuple[list[GraphNode], list[GraphPathSummary], list[int]]:
        view = self.get_graph_view(user_id=user_id)
        return _search_view_graph(view, query=query, limit=limit)

    def find_shared_entities(
        self,
        user_id: int,
        label: EntityLabel,
    ) -> list[SharedEntityItem]:
        view = self.get_graph_view(user_id=user_id, label_filter=label)
        return _compute_shared_entities(view, label=label)


class LocalNetworkXGraphStore:
    """Persistent NetworkX graph store for NEO4J_MODE=local and isolated testing."""

    mode = "local"

    def __init__(self, storage_path: Path) -> None:
        self.storage_path = storage_path
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._nodes: dict[str, GraphNode] = {}
        self._edges: dict[tuple[str, str, str], GraphEdge] = {}
        self._load()

    def _load(self) -> None:
        if not self.storage_path.exists():
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            for item in raw.get("nodes", []):
                node = GraphNode.model_validate(item)
                self._nodes[node.node_id] = node
            for item in raw.get("edges", []):
                edge = GraphEdge.model_validate(item)
                self._edges[(edge.source_id, edge.target_id, edge.relation_type)] = edge
        except Exception as exc:
            logger.warning("local_graph_load_failed", error=str(exc))

    def _save(self) -> None:
        payload = {
            "nodes": [n.model_dump() for n in self._nodes.values()],
            "edges": [e.model_dump() for e in self._edges.values()],
        }
        self.storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def upsert_paper_graph(self, validated: ValidatedPaperGraph) -> tuple[int, int]:
        with self._lock:
            self._nodes[validated.paper_node.node_id] = validated.paper_node
            for entity in validated.entity_nodes:
                self._nodes[entity.node_id] = entity
            for edge in validated.edges:
                self._edges[(edge.source_id, edge.target_id, edge.relation_type)] = edge
            self._save()
        return 1 + len(validated.entity_nodes), len(validated.edges)

    def delete_paper(self, paper_id: int) -> None:
        target_id = f"paper__{paper_id}"
        with self._lock:
            self._nodes.pop(target_id, None)
            self._edges = {
                k: v
                for k, v in self._edges.items()
                if v.source_id != target_id and v.target_id != target_id
            }
            # Remove orphaned non-paper entities with zero remaining edges
            referenced = {e.source_id for e in self._edges.values()} | {
                e.target_id for e in self._edges.values()
            }
            self._nodes = {
                nid: n
                for nid, n in self._nodes.items()
                if n.label == "Paper" or nid in referenced
            }
            self._save()

    def get_status(self, user_id: int) -> GraphStatusResponse:
        user_nodes = [n for n in self._nodes.values() if n.properties.get("user_id") == user_id]
        user_node_ids = {n.node_id for n in user_nodes}
        user_edges = [
            e
            for e in self._edges.values()
            if e.source_id in user_node_ids and e.target_id in user_node_ids
        ]
        counts: dict[str, int] = {}
        for node in user_nodes:
            counts[node.label] = counts.get(node.label, 0) + 1
        return GraphStatusResponse(
            mode=self.mode,
            connected=True,
            total_nodes=len(user_nodes),
            total_edges=len(user_edges),
            node_counts_by_label=counts,
        )

    def get_graph_view(
        self,
        user_id: int,
        label_filter: EntityLabel | None = None,
        search: str | None = None,
    ) -> GraphViewResponse:
        user_nodes = {
            nid: n
            for nid, n in self._nodes.items()
            if n.properties.get("user_id") == user_id
        }
        edges = [
            e
            for e in self._edges.values()
            if e.source_id in user_nodes and e.target_id in user_nodes
        ]

        if label_filter or (search and search.strip()):
            q = (search or "").strip().lower()
            matched_ids: set[str] = set()
            for nid, node in user_nodes.items():
                label_ok = not label_filter or node.label == label_filter
                search_ok = not q or q in node.name.lower()
                if label_ok and search_ok:
                    matched_ids.add(nid)

            expanded_ids = set(matched_ids)
            filtered_edges: list[GraphEdge] = []
            for e in edges:
                if e.source_id in matched_ids or e.target_id in matched_ids:
                    filtered_edges.append(e)
                    expanded_ids.add(e.source_id)
                    expanded_ids.add(e.target_id)
            return GraphViewResponse(
                nodes=[user_nodes[nid] for nid in expanded_ids if nid in user_nodes],
                edges=filtered_edges,
            )

        return GraphViewResponse(nodes=list(user_nodes.values()), edges=edges)

    def get_node_detail(self, user_id: int, node_id: str) -> GraphNodeDetailResponse | None:
        node = self._nodes.get(node_id)
        if node is None or node.properties.get("user_id") != user_id:
            return None

        edges = [
            e
            for e in self._edges.values()
            if (e.source_id == node_id or e.target_id == node_id)
            and self._nodes.get(e.source_id, node).properties.get("user_id") == user_id
            and self._nodes.get(e.target_id, node).properties.get("user_id") == user_id
        ]
        neighbor_ids = {
            e.target_id if e.source_id == node_id else e.source_id for e in edges
        }
        neighbors = [self._nodes[nid] for nid in neighbor_ids if nid in self._nodes]
        connected_papers: list[GraphNeighborPaper] = []
        for edge in edges:
            other_id = edge.target_id if edge.source_id == node_id else edge.source_id
            other = self._nodes.get(other_id)
            if other and other.label == "Paper" and other.paper_id is not None:
                connected_papers.append(
                    GraphNeighborPaper(
                        paper_id=other.paper_id,
                        title=other.name,
                        relation_type=edge.relation_type,
                        publication_year=other.properties.get("publication_year"),  # type: ignore[arg-type]
                    )
                )

        return GraphNodeDetailResponse(
            node=node,
            connected_papers=connected_papers,
            neighbors=neighbors,
            edges=edges,
        )

    def search_entities(
        self,
        user_id: int,
        query: str,
        limit: int = 8,
    ) -> tuple[list[GraphNode], list[GraphPathSummary], list[int]]:
        view = self.get_graph_view(user_id=user_id)
        return _search_view_graph(view, query=query, limit=limit)

    def find_shared_entities(
        self,
        user_id: int,
        label: EntityLabel,
    ) -> list[SharedEntityItem]:
        view = self.get_graph_view(user_id=user_id)
        return _compute_shared_entities(view, label=label)


def _search_view_graph(
    view: GraphViewResponse,
    query: str,
    limit: int = 8,
) -> tuple[list[GraphNode], list[GraphPathSummary], list[int]]:
    tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2}
    if not tokens:
        return [], [], []

    node_map = {n.node_id: n for n in view.nodes}
    scored_nodes: list[tuple[int, GraphNode]] = []
    for node in view.nodes:
        node_tokens = set(re.findall(r"[a-z0-9]+", node.name.lower()))
        overlap = len(tokens & node_tokens)
        if overlap > 0 or any(tok in node.name.lower() for tok in tokens if len(tok) >= 4):
            scored_nodes.append((max(1, overlap), node))

    scored_nodes.sort(key=lambda pair: pair[0], reverse=True)
    matched = [pair[1] for pair in scored_nodes[:limit]]
    matched_ids = {n.node_id for n in matched}

    paths: list[GraphPathSummary] = []
    discovered_papers: list[int] = []
    for n in matched:
        if n.label == "Paper" and n.paper_id is not None and n.paper_id not in discovered_papers:
            discovered_papers.append(n.paper_id)

    for edge in view.edges:
        if edge.source_id in matched_ids or edge.target_id in matched_ids:
            src = node_map.get(edge.source_id)
            dst = node_map.get(edge.target_id)
            if src and dst:
                paths.append(
                    GraphPathSummary(
                        source_name=src.name,
                        relation_type=edge.relation_type,
                        target_name=dst.name,
                        target_label=dst.label,
                    )
                )
                for end_node in (src, dst):
                    if (
                        end_node.label == "Paper"
                        and end_node.paper_id is not None
                        and end_node.paper_id not in discovered_papers
                    ):
                        discovered_papers.append(end_node.paper_id)

    return matched, paths[:20], discovered_papers


def _compute_shared_entities(
    view: GraphViewResponse,
    label: EntityLabel,
) -> list[SharedEntityItem]:
    node_map = {n.node_id: n for n in view.nodes}
    papers_by_entity: dict[str, list[GraphNode]] = {}
    for edge in view.edges:
        src = node_map.get(edge.source_id)
        dst = node_map.get(edge.target_id)
        if src and dst and src.label == "Paper" and dst.label == label:
            papers_by_entity.setdefault(dst.node_id, []).append(src)

    shared: list[SharedEntityItem] = []
    for entity_id, papers in papers_by_entity.items():
        if len(papers) >= 2:
            entity = node_map[entity_id]
            shared.append(
                SharedEntityItem(
                    node_id=entity.node_id,
                    label=entity.label,
                    name=entity.name,
                    paper_ids=[p.paper_id for p in papers if p.paper_id is not None],
                    paper_titles=[p.name for p in papers],
                )
            )
    shared.sort(key=lambda item: len(item.paper_ids), reverse=True)
    return shared


@lru_cache
def get_graph_store() -> GraphStoreProtocol:
    """Return configured Neo4j Bolt store or embedded NetworkX local graph store."""
    settings = get_settings()
    if settings.NEO4J_MODE.lower().strip() == "local":
        return LocalNetworkXGraphStore(storage_path=Path(settings.NEO4J_LOCAL_PATH).resolve())
    return Neo4jGraphStore(
        uri=settings.NEO4J_URI,
        user=settings.NEO4J_USER,
        password=settings.NEO4J_PASSWORD,
    )
