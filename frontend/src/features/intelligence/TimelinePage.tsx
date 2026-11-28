import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Award,
  CalendarRange,
  ExternalLink,
  Network,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartTooltip } from "@/components/ui/chart-tooltip";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { EmptyState, ErrorState } from "@/components/ui/state-views";
import { useTheme } from "@/lib/theme";
import { apiClient } from "@/services/apiClient";

export function TimelinePage() {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const [topicFilter, setTopicFilter] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");

  const {
    data: timeline,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["intelligence-timeline", topicFilter, yearFrom, yearTo],
    queryFn: () =>
      apiClient.getResearchTimeline({
        topic: topicFilter.trim() || undefined,
        year_from: yearFrom.trim() ? Number(yearFrom) : undefined,
        year_to: yearTo.trim() ? Number(yearTo) : undefined,
      }),
    retry: 1,
  });

  const gridColor = isDark ? "#262626" : "#E2E8F0";
  const tickColor = isDark ? "#A1A1AA" : "#64748B";

  const spanText =
    timeline?.min_year && timeline?.max_year
      ? timeline.min_year === timeline.max_year
        ? String(timeline.min_year)
        : `${timeline.min_year}–${timeline.max_year}`
      : "—";

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Temporal Intelligence"
        title="Research Evolution Timeline"
        description="Trace publication trends, landmark papers, and emerging topics grounded in paper metadata and Knowledge Graph connections."
        actions={
          <Button asChild variant="outline" size="sm">
            <Link to="/graph">
              <Network className="h-3.5 w-3.5" />
              Open Knowledge Graph
            </Link>
          </Button>
        }
      />

      {/* Filter Bar */}
      <GlassCard>
        <CardContent className="flex flex-wrap items-center gap-3 pt-5">
          <Input
            value={topicFilter}
            onChange={(e) => setTopicFilter(e.target.value)}
            placeholder="Filter by topic or keyword…"
            className="min-w-[200px] flex-1"
            aria-label="Filter timeline by topic"
          />
          <Input
            type="number"
            value={yearFrom}
            onChange={(e) => setYearFrom(e.target.value)}
            placeholder="From year"
            className="w-28"
            aria-label="From publication year"
          />
          <Input
            type="number"
            value={yearTo}
            onChange={(e) => setYearTo(e.target.value)}
            placeholder="To year"
            className="w-28"
            aria-label="To publication year"
          />
          {(topicFilter || yearFrom || yearTo) && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setTopicFilter("");
                setYearFrom("");
                setYearTo("");
              }}
            >
              Reset
            </Button>
          )}
        </CardContent>
      </GlassCard>

      {isError ? (
        <ErrorState
          title="Could not load research timeline"
          description={error instanceof Error ? error.message : "Backend API unavailable."}
          onRetry={() => refetch()}
        />
      ) : isLoading ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
            <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
            <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
            <LoadingSkeleton className="h-28 w-full rounded-[14px]" />
          </div>
          <LoadingSkeleton className="h-72 w-full rounded-[14px]" />
        </div>
      ) : !timeline || timeline.total_papers === 0 ? (
        <EmptyState
          title="No timeline papers found"
          description="Upload research papers (with publication years and Knowledge Graph extraction) to visualize developments over time."
          action={
            <Button asChild variant="outline">
              <Link to="/papers">Go to My Papers</Link>
            </Button>
          }
        />
      ) : (
        <>
          {/* Summary KPIs */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Corpus Papers"
              value={timeline.total_papers}
              icon={CalendarRange}
              accent="violet"
              description={`${timeline.dated_papers_count} dated • ${timeline.undated_papers_count} undated`}
            />
            <StatCard
              label="Publication Span"
              value={spanText}
              icon={TrendingUp}
              accent="blue"
              description="Observed publication years in uploaded corpus"
            />
            <StatCard
              label="Landmark Papers"
              value={timeline.key_papers.filter((p) => p.is_landmark).length}
              icon={Award}
              accent="emerald"
              description="Ranked by Knowledge Graph connectivity & links"
            />
            <StatCard
              label="Emerging Topics"
              value={timeline.emerging_topics.filter((t) => t.trend === "emerging").length}
              icon={Sparkles}
              accent="amber"
              description={`${timeline.emerging_topics.length} tracked research topics`}
            />
          </div>

          {/* Yearly Publications & Topics Chart */}
          {timeline.yearly_series.length > 0 && (
            <GlassCard>
              <CardHeader>
                <CardTitle className="text-base">Developments by Publication Year</CardTitle>
                <CardDescription>
                  Annual counts of uploaded papers alongside Knowledge Graph topics and algorithms
                </CardDescription>
              </CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={timeline.yearly_series}
                    margin={{ top: 10, right: 12, left: -12, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} strokeOpacity={0.5} />
                    <XAxis dataKey="year_label" tick={{ fill: tickColor, fontSize: 12 }} />
                    <YAxis allowDecimals={false} tick={{ fill: tickColor, fontSize: 12 }} />
                    <Tooltip content={<ChartTooltip />} />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Bar
                      dataKey="papers_count"
                      name="Papers"
                      fill="#A78BFA"
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      dataKey="topics_count"
                      name="Topics"
                      fill="#34D399"
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      dataKey="methods_count"
                      name="Algorithms"
                      fill="#60A5FA"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </GlassCard>
          )}

          {/* Emerging Topics & Landmark Papers */}
          <div className="grid gap-6 lg:grid-cols-2">
            <GlassCard>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Sparkles className="h-4 w-4 text-primary" />
                  Emerging & Tracked Topics
                </CardTitle>
                <CardDescription>
                  Click a topic to filter the timeline or jump into the Knowledge Graph.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {timeline.emerging_topics.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Extract Knowledge Graph entities or upload papers with keywords to populate topics.
                  </p>
                ) : (
                  timeline.emerging_topics.slice(0, 12).map((item) => (
                    <div
                      key={item.topic}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card/60 p-2.5 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setTopicFilter(item.topic)}
                          className="font-semibold text-foreground hover:text-primary"
                        >
                          {item.topic}
                        </button>
                        <Badge
                          variant={
                            item.trend === "emerging"
                              ? "success"
                              : item.trend === "growing"
                                ? "warning"
                                : "secondary"
                          }
                          className="capitalize"
                        >
                          {item.trend}
                        </Badge>
                      </div>
                      <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
                        <span>
                          {item.paper_count} paper{item.paper_count === 1 ? "" : "s"}
                          {item.first_year ? ` • ${item.first_year}–${item.latest_year}` : ""}
                        </span>
                        <Link
                          to={`/graph?search=${encodeURIComponent(item.topic)}`}
                          className="inline-flex items-center gap-1 text-primary hover:underline"
                        >
                          Graph
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </GlassCard>

            <GlassCard>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Award className="h-4 w-4 text-emerald-400" />
                  Important Papers
                </CardTitle>
                <CardDescription>
                  Ranked by Knowledge Graph connectivity, incoming citations, and indexed content.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {timeline.key_papers.map((paper) => (
                  <div
                    key={paper.paper_id}
                    className="rounded-lg border border-border bg-card/60 p-3 text-xs dark:border-[#292929] dark:bg-[#1C1C1C]"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <Link
                        to={`/papers/${paper.paper_id}`}
                        className="font-semibold text-foreground hover:text-primary"
                      >
                        {paper.title}
                      </Link>
                      <div className="flex items-center gap-1.5">
                        {paper.is_landmark && <Badge variant="success">Landmark</Badge>}
                        <Badge variant="outline">Score {paper.importance_score}</Badge>
                      </div>
                    </div>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {paper.authors || "Unknown"}
                      {paper.publication_year ? ` • ${paper.publication_year}` : ""}
                      {paper.venue ? ` • ${paper.venue}` : ""} • {paper.graph_degree} graph links
                    </p>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap gap-1">
                        {paper.algorithms.slice(0, 3).map((alg) => (
                          <Badge key={alg} variant="secondary">
                            {alg}
                          </Badge>
                        ))}
                      </div>
                      <Link
                        to={`/graph?search=${encodeURIComponent(paper.title)}`}
                        className="inline-flex items-center gap-1 text-[11px] text-primary hover:underline"
                      >
                        View in Graph
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    </div>
                  </div>
                ))}
              </CardContent>
            </GlassCard>
          </div>

          {/* Chronological Year-by-Year Timeline */}
          <GlassCard>
            <CardHeader>
              <CardTitle className="text-base">Chronological Literature Timeline</CardTitle>
              <CardDescription>
                Papers grouped by publication year with connected topics and Knowledge Graph links.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              {timeline.year_groups.map((group) => (
                <div
                  key={group.label}
                  className="relative border-l-2 border-primary/40 pl-5 dark:border-[#A78BFA]/50"
                >
                  <div className="absolute -left-[7px] top-1 h-3 w-3 rounded-full bg-primary dark:bg-[#A78BFA]" />
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-bold text-foreground">{group.label}</h3>
                    <Badge variant="secondary">{group.paper_count} papers</Badge>
                    {group.topics.slice(0, 4).map((t) => (
                      <Badge key={t} variant="outline">
                        {t}
                      </Badge>
                    ))}
                  </div>
                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    {group.papers.map((paper) => (
                      <div
                        key={paper.paper_id}
                        className="rq-zoom-card rounded-lg border border-border bg-card/70 p-3 text-xs dark:border-[#292929] dark:bg-[#151515]"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <Link
                            to={`/papers/${paper.paper_id}`}
                            className="font-semibold text-foreground hover:text-primary"
                          >
                            {paper.title}
                          </Link>
                          {paper.is_landmark && <Badge variant="success">Key Paper</Badge>}
                        </div>
                        <p className="mt-1 text-[11px] text-muted-foreground">
                          {paper.authors || "Unknown Authors"}
                          {paper.venue ? ` • ${paper.venue}` : ""}
                        </p>
                        {(paper.topics.length > 0 || paper.datasets.length > 0) && (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {paper.topics.slice(0, 3).map((t) => (
                              <Badge key={t} variant="secondary">
                                {t}
                              </Badge>
                            ))}
                            {paper.datasets.slice(0, 2).map((d) => (
                              <Badge key={d} variant="outline">
                                {d}
                              </Badge>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </CardContent>
          </GlassCard>
        </>
      )}
    </div>
  );
}
