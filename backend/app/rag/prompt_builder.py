from app.retrieval.fusion import FusedCandidate

RAG_SYSTEM_INSTRUCTION = """You are ResearchIQ, an academic research intelligence assistant.
Answer the user's question ONLY using the numbered evidence passages provided in the prompt.

Strict rules:
1. Cite every factual claim inline using the exact source tag, e.g. [S1], [S2], alongside the paper
   title and page number when helpful.
2. Never invent, extrapolate, or cite any source tag or paper that is not in the provided context.
3. Structure your response clearly with two sections:
   ### Evidence
   Direct findings observed in the cited sources with inline [S#] references.
   ### Interpretation & Synthesis
   Concise synthesis or cross-paper comparison grounded in the evidence above
   (explicitly labeled as interpretation).
4. If the provided passages do not contain enough evidence to answer the question, state clearly:
   "Insufficient evidence in the uploaded papers to answer this question reliably."
   and explain what information is missing instead of guessing."""


def build_rag_prompt(
    question: str,
    candidates: list[FusedCandidate],
    history_turns: list[tuple[str, str]] | None = None,
) -> str:
    """Construct numbered source context and multi-turn prompt for Gemini synthesis."""
    source_blocks: list[str] = []
    for idx, item in enumerate(candidates, start=1):
        author_line = f" | Authors: {item.authors}" if item.authors else ""
        source_blocks.append(
            f"[S{idx}] Paper: {item.paper_title}{author_line} | "
            f"Page: {item.page_number} | Section: {item.section_name} | Chunk: {item.chunk_id}\n"
            f"{item.content}"
        )

    context_text = "\n\n---\n\n".join(source_blocks)
    history_block = ""
    if history_turns:
        formatted_turns = [
            f"{role.upper()}: {text[:500]}" for role, text in history_turns[-4:]
        ]
        history_block = "Recent Conversation Context:\n" + "\n".join(formatted_turns) + "\n\n"

    return (
        f"{history_block}"
        f"Retrieved Research Evidence:\n{context_text}\n\n"
        f"Research Question:\n{question}\n\n"
        f"Provide an evidence-first academic answer citing [S1]..[S{len(candidates)}]."
    )
