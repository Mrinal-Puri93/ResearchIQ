import { cn } from "@/lib/utils";

interface TooltipEntry {
  name?: string;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
}

export interface ChartTooltipProps {
  active?: boolean;
  payload?: TooltipEntry[];
  label?: string | number;
  unit?: string;
  valueFormatter?: (value: number | string, name?: string) => string;
  className?: string;
}

/**
 * Custom glassmorphic Recharts tooltip aligned with Midnight Black and Light
 * ResearchIQ tokens, displaying tabular values and clear series color indicators.
 */
export function ChartTooltip({
  active,
  payload,
  label,
  unit = "",
  valueFormatter,
  className,
}: ChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  return (
    <div
      className={cn(
        "rq-glass-card min-w-[160px] px-3 py-2.5 text-xs text-card-foreground shadow-xl",
        className
      )}
    >
      {label !== undefined && label !== "" && (
        <p className="mb-1.5 border-b border-border/60 pb-1 font-semibold text-foreground dark:border-[#292929]">
          {label}
        </p>
      )}
      <div className="space-y-1">
        {payload.map((entry, idx) => {
          const rawVal = entry.value ?? 0;
          const displayVal = valueFormatter
            ? valueFormatter(rawVal, entry.name)
            : typeof rawVal === "number"
            ? `${Number.isInteger(rawVal) ? rawVal : rawVal.toFixed(1)}${unit}`
            : `${rawVal}${unit}`;

          return (
            <div key={`${entry.dataKey ?? entry.name ?? idx}`} className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 text-muted-foreground dark:text-[#A1A1AA]">
                <span
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: entry.color || "#A78BFA" }}
                />
                <span>{entry.name}</span>
              </span>
              <span className="font-semibold tabular-nums text-foreground dark:text-white">
                {displayVal}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
