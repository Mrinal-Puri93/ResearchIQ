import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { Activity } from "lucide-react";

import { PrimaryButton, SecondaryButton } from "@/components/ui/button";
import { GlassCard } from "@/components/ui/glass-card";
import { MarkdownRenderer } from "@/components/ui/markdown-renderer";
import { SectionHeader } from "@/components/ui/section-header";
import { Select } from "@/components/ui/select";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import type { CitationItem } from "@/types/api";

describe("UI Components", () => {
  it("renders markdown formatting and converts [S#] markers into clickable page links", () => {
    const citations: CitationItem[] = [
      {
        source_label: "S1",
        paper_id: 42,
        paper_title: "Hybrid RAG Evaluation",
        authors: "A. Researcher",
        page_number: 7,
        section_name: "Results",
        chunk_id: "chunk-42-7",
        snippet: "Reciprocal Rank Fusion improves recall.",
        rerank_score: 0.91,
        verified: true,
      },
    ];

    render(
      <MemoryRouter>
        <MarkdownRenderer
          content={"### Key Findings\nHybrid fusion boosts recall **significantly** [S1]."}
          citations={citations}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("Key Findings")).toBeInTheDocument();
    expect(screen.getByText("significantly")).toBeInTheDocument();

    const citationLink = screen.getByRole("link", { name: /\[S1,\s*p\.7\]/ });
    expect(citationLink).toHaveAttribute("href", "/papers/42?page=7");
  });

  it("renders EmptyState and ErrorState with retry handler", () => {
    const onRetry = vi.fn();
    render(
      <>
        <EmptyState title="No papers" description="Upload a PDF to start." />
        <ErrorState title="Load error" description="Backend unreachable." onRetry={onRetry} />
      </>
    );

    expect(screen.getByText("No papers")).toBeInTheDocument();
    expect(screen.getByText("Backend unreachable.")).toBeInTheDocument();
    screen.getByRole("button", { name: "Retry" }).click();
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("renders Phase B GlassCard, StatCard, SectionHeader, PrimaryButton, SecondaryButton, Select, and LoadingSkeleton", () => {
    const onSelectChange = vi.fn();
    render(
      <div className="dark">
        <SectionHeader
          eyebrow="Overview"
          title="Analytics Header"
          description="Live corpus summary"
          icon={Activity}
          actions={
            <>
              <PrimaryButton>Primary</PrimaryButton>
              <SecondaryButton>Secondary</SecondaryButton>
            </>
          }
        />
        <GlassCard interactive data-testid="glass-card">
          <StatCard
            label="Indexed Papers"
            value={12}
            icon={Activity}
            accent="emerald"
            progress={75}
            description="75% indexed"
          />
          <Select aria-label="Filter scope" defaultValue="all" onChange={onSelectChange}>
            <option value="all">All</option>
            <option value="indexed">Indexed</option>
          </Select>
          <LoadingSkeleton className="h-4 w-24" count={2} />
        </GlassCard>
      </div>
    );

    expect(screen.getByText("Analytics Header")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Primary" })).toHaveClass("rq-zoom-btn");
    expect(screen.getByRole("button", { name: "Secondary" })).toHaveClass("rq-zoom-btn");
    expect(screen.getByTestId("glass-card")).toHaveClass("rq-glass-card", "rq-glass-interactive");
    expect(screen.getByText("Indexed Papers")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("combobox", { name: "Filter scope" }), {
      target: { value: "indexed" },
    });
    expect(onSelectChange).toHaveBeenCalledTimes(1);
  });
});
