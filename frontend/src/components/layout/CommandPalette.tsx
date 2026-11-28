import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FileText, Moon, RefreshCw, Search, Sun, X } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { NAV_ITEMS } from "@/components/layout/Sidebar";
import { Badge } from "@/components/ui/badge";
import { useToast } from "@/components/ui/toast";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { apiClient } from "@/services/apiClient";

interface CommandItem {
  id: string;
  group: "Navigate" | "Actions" | "Research Papers";
  label: string;
  subtitle?: string;
  keywords?: string;
  badge?: string;
  icon: React.ComponentType<{ className?: string }>;
  onSelect: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

export function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { theme, toggleTheme } = useTheme();
  const { toast } = useToast();

  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const { data: papers = [] } = useQuery({
    queryKey: ["command-palette-papers"],
    queryFn: () => apiClient.listPapers(),
    enabled: open,
    staleTime: 30_000,
    retry: false,
  });

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  const items = useMemo<CommandItem[]>(() => {
    const navItems: CommandItem[] = NAV_ITEMS.map((nav) => ({
      id: `nav-${nav.path}`,
      group: "Navigate",
      label: nav.label,
      subtitle: nav.description,
      keywords: `${nav.label} ${nav.path} ${nav.description}`,
      icon: nav.icon,
      onSelect: () => {
        navigate(nav.path);
        onClose();
      },
    }));

    const actionItems: CommandItem[] = [
      {
        id: "action-theme",
        group: "Actions",
        label: theme === "dark" ? "Switch to Light Mode" : "Switch to Midnight Black Mode",
        subtitle: "Toggle visual color appearance",
        keywords: "theme appearance dark light midnight violet",
        icon: theme === "dark" ? Sun : Moon,
        onSelect: () => {
          toggleTheme();
          onClose();
        },
      },
      {
        id: "action-refresh-health",
        group: "Actions",
        label: "Refresh Backend & Service Health",
        subtitle: "Re-poll API, PostgreSQL, Qdrant, and Graph status",
        keywords: "refresh health api status database qdrant neo4j",
        icon: RefreshCw,
        onSelect: () => {
          queryClient.invalidateQueries({ queryKey: ["health"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
          toast({
            title: "Health checks refreshed",
            description: "Requested live backend and database status.",
            variant: "default",
          });
          onClose();
        },
      },
    ];

    const paperItems: CommandItem[] = papers.map((paper) => ({
      id: `paper-${paper.id}`,
      group: "Research Papers",
      label: paper.title,
      subtitle: `${paper.authors || paper.file_name}${
        paper.publication_year ? ` • ${paper.publication_year}` : ""
      }`,
      badge: paper.embedding_status,
      keywords: `${paper.title} ${paper.authors ?? ""} ${paper.file_name}`,
      icon: FileText,
      onSelect: () => {
        navigate(`/papers/${paper.id}`);
        onClose();
      },
    }));

    return [...navItems, ...actionItems, ...paperItems];
  }, [navigate, onClose, papers, queryClient, theme, toast, toggleTheme]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items.slice(0, 14);
    return items.filter((item) => {
      const haystack = `${item.label} ${item.subtitle ?? ""} ${item.keywords ?? ""}`.toLowerCase();
      return haystack.includes(q);
    });
  }, [items, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  if (!open) return null;

  const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (filtered.length === 0) return;

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % filtered.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => (prev - 1 + filtered.length) % filtered.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      filtered[activeIndex]?.onSelect();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/55 px-4 pt-[12vh] backdrop-blur-sm dark:bg-black/75"
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      onKeyDown={handleKeyDown}
    >
      <div className="rq-glass-card w-full max-w-xl overflow-hidden text-card-foreground shadow-2xl">
        <div className="flex items-center gap-2.5 border-b border-border px-4 py-3 dark:border-[#292929]">
          <Search className="h-4 w-4 shrink-0 text-primary" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to a workspace section, action, or research paper…"
            aria-label="Command search"
            className="w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close command palette"
            className="rq-zoom-btn rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground dark:hover:bg-[#1C1C1C]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[360px] overflow-y-auto p-2" role="listbox" aria-label="Commands">
          {filtered.length === 0 ? (
            <div className="px-4 py-8 text-center text-xs text-muted-foreground">
              No matching routes, actions, or research papers found.
            </div>
          ) : (
            filtered.map((item, idx) => {
              const Icon = item.icon;
              const isSelected = idx === activeIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={item.onSelect}
                  className={cn(
                    "flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-xs transition-colors duration-150",
                    isSelected
                      ? "bg-primary/10 text-foreground dark:bg-[#1C1C1C]"
                      : "text-muted-foreground hover:bg-muted/50 hover:text-foreground dark:hover:bg-[#1C1C1C]/70"
                  )}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span
                      className={cn(
                        "h-5 w-0.5 shrink-0 rounded-full transition-colors",
                        isSelected ? "bg-primary" : "bg-transparent"
                      )}
                    />
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0",
                        isSelected ? "text-primary" : "text-muted-foreground"
                      )}
                    />
                    <div className="min-w-0">
                      <p className="truncate font-medium text-foreground">{item.label}</p>
                      {item.subtitle && (
                        <p className="truncate text-[11px] text-muted-foreground">{item.subtitle}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {item.badge && (
                      <Badge variant="outline" className="text-[10px]">
                        {item.badge}
                      </Badge>
                    )}
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
                      {item.group}
                    </span>
                    <ArrowRight
                      className={cn(
                        "h-3.5 w-3.5 transition-opacity",
                        isSelected ? "text-primary opacity-100" : "opacity-0"
                      )}
                    />
                  </div>
                </button>
              );
            })
          )}
        </div>

        <div className="flex items-center justify-between border-t border-border bg-muted/30 px-4 py-2 text-[11px] text-muted-foreground dark:border-[#292929] dark:bg-[#1C1C1C]/60">
          <div className="flex items-center gap-3">
            <span>
              <kbd className="rounded border px-1.5 py-0.5 font-mono text-[10px] dark:border-[#292929] dark:bg-[#151515]">
                ↑↓
              </kbd>{" "}
              navigate
            </span>
            <span>
              <kbd className="rounded border px-1.5 py-0.5 font-mono text-[10px] dark:border-[#292929] dark:bg-[#151515]">
                Enter
              </kbd>{" "}
              open
            </span>
            <span>
              <kbd className="rounded border px-1.5 py-0.5 font-mono text-[10px] dark:border-[#292929] dark:bg-[#151515]">
                Esc
              </kbd>{" "}
              close
            </span>
          </div>
          <span>{filtered.length} result(s)</span>
        </div>
      </div>
    </div>
  );
}
