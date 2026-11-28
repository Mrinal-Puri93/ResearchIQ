import * as React from "react";
import type { LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

export interface SectionHeaderProps {
  title: string;
  description?: React.ReactNode;
  eyebrow?: string;
  icon?: LucideIcon;
  actions?: React.ReactNode;
  className?: string;
}

/**
 * Consistent typographic page or section header for ResearchIQ modules.
 */
export function SectionHeader({
  title,
  description,
  eyebrow,
  icon: Icon,
  actions,
  className,
}: SectionHeaderProps) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-4", className)}>
      <div className="space-y-1">
        {eyebrow && (
          <p className="text-[11px] font-semibold uppercase tracking-wider text-primary dark:text-[#A78BFA]">
            {eyebrow}
          </p>
        )}
        <h2 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground sm:text-lg">
          {Icon && <Icon className="h-4 w-4 shrink-0 text-primary dark:text-[#A78BFA]" />}
          <span>{title}</span>
        </h2>
        {description && (
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
