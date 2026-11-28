import * as React from "react";
import type { LucideIcon } from "lucide-react";

import { CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { HoverCard } from "@/components/ui/hover-card";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export type StatAccent = "violet" | "emerald" | "blue" | "amber";

const ACCENT_ICON_STYLES: Record<StatAccent, string> = {
  violet: "bg-primary/10 text-primary dark:bg-[#A78BFA]/15 dark:text-[#A78BFA]",
  emerald: "bg-emerald-500/10 text-emerald-600 dark:bg-[#34D399]/15 dark:text-[#34D399]",
  blue: "bg-blue-500/10 text-blue-600 dark:bg-[#60A5FA]/15 dark:text-[#60A5FA]",
  amber: "bg-amber-500/10 text-amber-600 dark:bg-[#FBBF24]/15 dark:text-[#FBBF24]",
};

const ACCENT_BAR_STYLES: Record<StatAccent, string> = {
  violet: "bg-primary dark:bg-[#A78BFA]",
  emerald: "bg-emerald-500 dark:bg-[#34D399]",
  blue: "bg-blue-500 dark:bg-[#60A5FA]",
  amber: "bg-amber-500 dark:bg-[#FBBF24]",
};

export interface StatCardProps {
  label: string;
  value: React.ReactNode;
  icon: LucideIcon;
  accent?: StatAccent;
  badge?: React.ReactNode;
  description?: React.ReactNode;
  progress?: number;
  loading?: boolean;
  hoverContent?: React.ReactNode;
  hoverAlign?: "start" | "center" | "end";
  className?: string;
}

/**
 * Reusable Glassmorphic KPI metric card with tabular numerals, semantic icon
 * accenting, optional ratio progress bar, skeleton loading, and HoverCard details.
 */
export function StatCard({
  label,
  value,
  icon: Icon,
  accent = "violet",
  badge,
  description,
  progress,
  loading = false,
  hoverContent,
  hoverAlign = "start",
  className,
}: StatCardProps) {
  const card = (
    <GlassCard interactive className={cn("w-full cursor-default", className)}>
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardDescription className="text-xs font-medium uppercase tracking-wider">
          {label}
        </CardDescription>
        <span className={cn("rounded-lg p-1.5", ACCENT_ICON_STYLES[accent])}>
          <Icon className="rq-zoom-icon h-4 w-4" />
        </span>
      </CardHeader>
      <CardContent>
        {loading ? (
          <LoadingSkeleton className="h-8 w-24" />
        ) : (
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-3xl font-bold tracking-tight tabular-nums">{value}</span>
            {badge}
          </div>
        )}

        {typeof progress === "number" && (
          <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-secondary dark:bg-[#1C1C1C]">
            <div
              className={cn("h-full rounded-full transition-all duration-300", ACCENT_BAR_STYLES[accent])}
              style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
            />
          </div>
        )}

        {description && (
          <p className="mt-1.5 text-xs text-muted-foreground">{description}</p>
        )}
      </CardContent>
    </GlassCard>
  );

  if (!hoverContent) return card;

  return (
    <HoverCard side="bottom" align={hoverAlign} triggerClassName="w-full" content={hoverContent}>
      {card}
    </HoverCard>
  );
}
