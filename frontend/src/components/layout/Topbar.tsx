import { Menu, Moon, Search, Sun } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { useTheme } from "@/lib/theme";
import type { HealthResponse } from "@/types/api";

interface TopbarProps {
  title: string;
  onMenuClick: () => void;
  onOpenCommandPalette?: () => void;
  health?: HealthResponse;
  healthError?: boolean;
}

export function Topbar({
  title,
  onMenuClick,
  onOpenCommandPalette,
  health,
  healthError,
}: TopbarProps) {
  const { theme, toggleTheme } = useTheme();
  const themeLabel = theme === "dark" ? "Switch to light mode" : "Switch to dark mode";

  return (
    <header className="rq-glass sticky top-0 z-30 flex h-16 items-center justify-between border-b border-border bg-card/90 px-4 dark:border-[#292929] dark:bg-[#080808]/85 sm:px-6">
      <div className="flex items-center gap-3">
        <SimpleTooltip label="Open navigation" side="bottom">
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={onMenuClick}
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </Button>
        </SimpleTooltip>
        <div>
          <h1 className="text-base font-semibold tracking-tight sm:text-lg">{title}</h1>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        {onOpenCommandPalette && (
          <SimpleTooltip
            label="Command Palette (Ctrl+K)"
            description="Quickly jump to routes, papers, or workspace actions"
            side="bottom"
          >
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onOpenCommandPalette}
              className="hidden items-center gap-2 text-xs text-muted-foreground sm:inline-flex"
            >
              <Search className="h-3.5 w-3.5" />
              <span>Quick Jump</span>
              <kbd className="rounded border px-1.5 py-0.5 font-mono text-[10px] text-foreground dark:border-[#292929] dark:bg-[#1C1C1C]">
                Ctrl K
              </kbd>
            </Button>
          </SimpleTooltip>
        )}

        <SimpleTooltip
          asChild={false}
          side="bottom"
          label={
            healthError
              ? "Backend unreachable"
              : health?.database.connected
              ? "API & Database Online"
              : health
              ? "Database Initializing"
              : "Checking API health"
          }
          description={
            healthError
              ? "Start the FastAPI backend to enable uploads, search, and RAG."
              : health?.database.connected
              ? "PostgreSQL metadata store and ResearchIQ API are ready."
              : "Waiting for PostgreSQL connection before queries run."
          }
        >
          {healthError ? (
            <Badge variant="destructive" className="cursor-default">
              API Offline
            </Badge>
          ) : health ? (
            <Badge
              variant={health.database.connected ? "success" : "warning"}
              className="cursor-default"
            >
              {health.database.connected ? "API + DB Ready" : "API Ready • DB Pending"}
            </Badge>
          ) : (
            <Badge variant="secondary" className="cursor-default">
              Checking API…
            </Badge>
          )}
        </SimpleTooltip>

        <SimpleTooltip
          label={themeLabel}
          description="Toggle between crisp true-black dark and light themes"
          side="bottom"
        >
          <Button
            variant="outline"
            size="icon"
            onClick={toggleTheme}
            aria-label={themeLabel}
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </Button>
        </SimpleTooltip>
      </div>
    </header>
  );
}
