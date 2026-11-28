import csv
import html
import io

import pymupdf

from app.schemas.agents import PaperComparisonResult
from app.schemas.rag import CitationItem


def _format_citations(citations: list[CitationItem]) -> str:
    if not citations:
        return ""
    return "; ".join(
        f"[{c.source_label}] {c.paper_title} (p. {c.page_number}, {c.section_name})"
        for c in citations
    )


def build_comparison_matrix_csv(
    result: PaperComparisonResult,
    focus_query: str = "",
) -> bytes:
    """Serialize a structured PaperComparisonResult matrix and citations into UTF-8 CSV."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    if focus_query.strip():
        writer.writerow(["Focus", focus_query.strip()])
    if result.cross_paper_synthesis.strip():
        writer.writerow(["Cross-Paper Synthesis", result.cross_paper_synthesis.strip()])
    writer.writerow([])

    writer.writerow(
        [
            "Paper ID",
            "Title",
            "Authors",
            "Year",
            "Objectives",
            "Methodology",
            "Algorithms",
            "Datasets",
            "Evaluation Metrics",
            "Results",
            "Limitations",
            "Citations",
        ]
    )

    for entry in result.papers:
        writer.writerow(
            [
                entry.paper_id,
                entry.paper_title,
                entry.authors or "",
                entry.publication_year or "",
                entry.objectives,
                entry.methodology,
                "; ".join(entry.algorithms),
                "; ".join(entry.datasets),
                "; ".join(entry.evaluation_metrics),
                entry.results,
                entry.limitations,
                _format_citations(entry.citations),
            ]
        )

    return buffer.getvalue().encode("utf-8-sig")


def build_comparison_matrix_pdf(
    result: PaperComparisonResult,
    focus_query: str = "",
) -> bytes:
    """Render a landscape multi-page Literature Review Matrix PDF with verified citations."""
    rows_html: list[str] = []
    for entry in result.papers:
        cite_badges = ", ".join(
            f"[{html.escape(c.source_label)}] p.{c.page_number}" for c in entry.citations
        )
        rows_html.append(
            "<tr>"
            f"<td><strong>{html.escape(entry.paper_title)}</strong><br/>"
            f"<span class='meta'>{html.escape(entry.authors or 'Unknown')}"
            f"{f' ({entry.publication_year})' if entry.publication_year else ''}</span></td>"
            f"<td>{html.escape(entry.objectives)}</td>"
            f"<td>{html.escape(entry.methodology)}</td>"
            f"<td>{html.escape(', '.join(entry.algorithms) or 'Not reported')}</td>"
            f"<td>{html.escape(', '.join(entry.datasets) or 'Not reported')}</td>"
            f"<td>{html.escape(', '.join(entry.evaluation_metrics) or 'Not reported')}</td>"
            f"<td>{html.escape(entry.results)}</td>"
            f"<td>{html.escape(entry.limitations)}</td>"
            f"<td>{cite_badges or '—'}</td>"
            "</tr>"
        )

    citations_html: list[str] = []
    for c in result.citations:
        citations_html.append(
            "<li>"
            f"<strong>[{html.escape(c.source_label)}]</strong> "
            f"{html.escape(c.paper_title)} — p. {c.page_number} "
            f"({html.escape(c.section_name)}): "
            f"<span class='meta'>{html.escape(c.snippet)}</span>"
            "</li>"
        )

    html_doc = f"""
    <html>
      <head>
        <style>
          body {{ font-family: sans-serif; font-size: 8.5pt; color: #111827; }}
          h1 {{ font-size: 15pt; margin: 0 0 4pt 0; color: #1e1b4b; }}
          h2 {{ font-size: 11pt; margin: 12pt 0 4pt 0; color: #312e81; }}
          p {{ margin: 0 0 6pt 0; line-height: 1.35; }}
          .meta {{ color: #4b5563; font-size: 7.5pt; }}
          table {{ width: 100%; border-collapse: collapse; margin-top: 6pt; }}
          th, td {{ border: 0.6pt solid #cbd5e1; padding: 4pt; vertical-align: top; text-align: left; font-size: 7.5pt; }}
          th {{ background-color: #eef2ff; color: #1e1b4b; font-weight: bold; }}
          ul {{ margin: 4pt 0 0 12pt; padding: 0; }}
          li {{ margin-bottom: 3pt; font-size: 7.5pt; line-height: 1.3; }}
        </style>
      </head>
      <body>
        <h1>ResearchIQ Literature Review Matrix</h1>
        {f"<p class='meta'><strong>Focus:</strong> {html.escape(focus_query.strip())}</p>" if focus_query.strip() else ""}
        <p><strong>Synthesis:</strong> {html.escape(result.cross_paper_synthesis)}</p>
        <table>
          <thead>
            <tr>
              <th width="14%">Paper</th>
              <th width="12%">Objectives</th>
              <th width="13%">Methodology</th>
              <th width="9%">Algorithms</th>
              <th width="9%">Datasets</th>
              <th width="9%">Metrics</th>
              <th width="13%">Results</th>
              <th width="13%">Limitations</th>
              <th width="8%">Citations</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows_html)}
          </tbody>
        </table>
        {f"<h2>Supporting Citations ({len(result.citations)})</h2><ul>{''.join(citations_html)}</ul>" if citations_html else ""}
      </body>
    </html>
    """

    story = pymupdf.Story(html=html_doc)
    page_rect = pymupdf.paper_rect("a4-l")
    content_rect = page_rect + (28, 28, -28, -28)

    out_buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(out_buffer)
    more = True
    while more:
        dev = writer.begin_page(page_rect)
        more, _ = story.place(content_rect)
        story.draw(dev, None)
        writer.end_page()
    writer.close()
    return out_buffer.getvalue()
