import { useEffect } from "react";
import {
  Activity,
  BookOpenCheck,
  Bookmark,
  CalendarRange,
  ClipboardCheck,
  FileCheck2,
  FileSearch,
  Files,
  GitCompareArrows,
  LayoutDashboard,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";

import { SimpleTooltip, TooltipProvider } from "@/components/ui/tooltip";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

export const NAV_GROUPS = [
  "MAIN",
  "RESEARCH TOOLS",
  "ANALYTICS",
  "PREFERENCES",
] as const;

export type NavGroup = (typeof NAV_GROUPS)[number];

export const NAV_ITEMS = [
  {
    label: "Dashboard",
    path: "/",
    icon: LayoutDashboard,
    group: "MAIN" as NavGroup,
    description: "Library metrics, recent activity, and quick workflows",
  },
  {
    label: "My Papers",
    path: "/papers",
    icon: Files,
    group: "MAIN" as NavGroup,
    description: "Upload PDFs, search papers, and manage vector indexing",
  },
  {
    label: "Workspace",
    path: "/workspace",
    icon: Bookmark,
    group: "MAIN" as NavGroup,
    description: "Bookmarks, personal notes, paper collections, and reading progress",
  },
  {
    label: "AI Research Assistant",
    path: "/assistant",
    icon: Sparkles,
    group: "MAIN" as NavGroup,
    description: "Ask grounded questions with page-level citations",
  },
  {
    label: "Paper Comparison",
    path: "/compare",
    icon: GitCompareArrows,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Compare methodologies, datasets, and findings side by side",
  },
  {
    label: "Claim Explorer",
    path: "/claims",
    icon: FileCheck2,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Verify empirical claims against page-linked evidence passages",
  },
  {
    label: "Contradictions",
    path: "/contradictions",
    icon: Scale,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Compare conflicting findings against experimental conditions",
  },
  {
    label: "Timeline",
    path: "/timeline",
    icon: CalendarRange,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Explore publication years, key papers, and emerging topics",
  },
  {
    label: "Reproducibility",
    path: "/reproducibility",
    icon: ClipboardCheck,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Audit hyperparameters, datasets, code links, and missing settings",
  },
  {
    label: "Research Gaps",
    path: "/gaps",
    icon: FileSearch,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Detect contradictory claims and underexplored directions",
  },
  {
    label: "Literature Review",
    path: "/review",
    icon: BookOpenCheck,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Synthesize structured multi-paper academic reviews",
  },
  {
    label: "Knowledge Graph",
    path: "/graph",
    icon: Network,
    group: "RESEARCH TOOLS" as NavGroup,
    description: "Explore concepts, methods, datasets, and shared links",
  },
  {
    label: "Evaluation",
    path: "/evaluation",
    icon: Activity,
    group: "ANALYTICS" as NavGroup,
    description: "Measure RAGAS faithfulness, retrieval, and citation accuracy",
  },
  {
    label: "Settings",
    path: "/settings",
    icon: Settings,
    group: "PREFERENCES" as NavGroup,
    description: "Account access, theme preferences, and service status",
  },
] as const;

interface SidebarProps {
  open: boolean;
  onClose: () => void;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

function getUserInitials(name?: string | null): string {
  if (!name?.trim()) return "RQ";
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function Sidebar({
  open,
  onClose,
  collapsed = false,
  onToggleCollapse,
}: SidebarProps) {
  const { user } = useAuth();
  const { pathname } = useLocation();

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, open]);

  const userDisplayName = user ? user.full_name : "ResearchIQ Workspace";
  const userSubtext = user ? user.email : "Local Session • Sign in via Settings";
  const userInitials = getUserInitials(user?.full_name);

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-[2px] lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Workspace sidebar"
        data-collapsed={collapsed ? "true" : "false"}
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-border bg-card transition-[width,transform] duration-200 ease-out motion-reduce:transition-none dark:border-[#262626] dark:bg-[#080808] lg:static lg:translate-x-0",
          collapsed ? "lg:w-[72px]" : "lg:w-64",
          open ? "translate-x-0" : "-translate-x-full"
        )}
      >
        {/* Brand Header & Collapse Control */}
        <div
          className={cn(
            "flex h-16 items-center border-b border-border dark:border-[#262626]",
            collapsed ? "justify-between px-4 lg:justify-center lg:px-2" : "justify-between px-4"
          )}
        >
          <div className={cn("flex items-center gap-2.5", collapsed && "lg:hidden")}>
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground shadow-sm dark:bg-[#A78BFA] dark:text-[#080808]">
              RQ
            </div>
            <div className="min-w-0">
              <span className="block truncate text-sm font-bold tracking-tight text-foreground">
                ResearchIQ
              </span>
              <span className="block truncate text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                Academic AI Platform
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1">
            {onToggleCollapse && (
              <SimpleTooltip
                label={collapsed ? "Expand sidebar ([)" : "Collapse sidebar ([)"}
                side="right"
              >
                <button
                  type="button"
                  onClick={onToggleCollapse}
                  aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                  aria-expanded={!collapsed}
                  className="rq-zoom-btn hidden rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:inline-flex dark:text-[#A1A1AA] dark:hover:bg-[#1C1C1C] dark:hover:text-white"
                >
                  {collapsed ? (
                    <PanelLeftOpen className="h-4 w-4" />
                  ) : (
                    <PanelLeftClose className="h-4 w-4" />
                  )}
                </button>
              </SimpleTooltip>
            )}

            <SimpleTooltip label="Close menu" side="right">
              <button
                type="button"
                onClick={onClose}
                className="rq-zoom-btn rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden dark:text-[#A1A1AA] dark:hover:bg-[#1C1C1C] dark:hover:text-white"
                aria-label="Close navigation"
              >
                <X className="h-4 w-4" />
              </button>
            </SimpleTooltip>
          </div>
        </div>

        {/* Grouped Navigation */}
        <TooltipProvider delayDuration={220} skipDelayDuration={80}>
          <nav
            className={cn(
              "flex-1 space-y-5 overflow-y-auto py-4",
              collapsed ? "px-3 lg:px-2" : "px-3"
            )}
            aria-label="Primary"
          >
            {NAV_GROUPS.map((group) => {
              const groupItems = NAV_ITEMS.filter((item) => item.group === group);
              return (
                <div key={group} className="space-y-1">
                  <div
                    className={cn(
                      "px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/80 dark:text-[#A1A1AA]/70",
                      collapsed && "lg:hidden"
                    )}
                  >
                    {group}
                  </div>
                  {collapsed && (
                    <div
                      aria-hidden="true"
                      className="mx-auto mb-1.5 hidden h-px w-6 bg-border dark:bg-[#262626] lg:block"
                    />
                  )}

                  {groupItems.map((item) => {
                    const Icon = item.icon;
                    const isActive =
                      item.path === "/"
                        ? pathname === "/"
                        : pathname === item.path || pathname.startsWith(`${item.path}/`);

                    return (
                      <SimpleTooltip
                        key={item.path}
                        label={item.label}
                        description={item.description}
                        side="right"
                      >
                        <NavLink
                          to={item.path}
                          end={item.path === "/"}
                          onClick={onClose}
                          aria-label={item.label}
                          aria-current={isActive ? "page" : undefined}
                          className={cn(
                            "rq-zoom-nav group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                            collapsed && "lg:justify-center lg:px-0 lg:py-2.5",
                            isActive
                              ? "bg-primary/10 text-primary dark:bg-[#1C1C1C] dark:text-white"
                              : "text-muted-foreground hover:bg-muted hover:text-foreground dark:text-[#A1A1AA] dark:hover:bg-[#1C1C1C] dark:hover:text-white"
                          )}
                        >
                          {isActive && (
                            <span
                              aria-hidden="true"
                              className="absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-r-full bg-primary dark:bg-[#A78BFA]"
                            />
                          )}
                          <Icon
                            className={cn(
                              "h-4 w-4 shrink-0",
                              isActive
                                ? "text-primary dark:text-[#A78BFA]"
                                : "text-current group-hover:text-foreground dark:group-hover:text-white"
                            )}
                          />
                          <span className={cn("truncate", collapsed && "lg:sr-only")}>
                            {item.label}
                          </span>
                        </NavLink>
                      </SimpleTooltip>
                    );
                  })}
                </div>
              );
            })}
          </nav>
        </TooltipProvider>

        {/* User Profile Footer */}
        <div className={cn("border-t border-border p-3 dark:border-[#262626]", collapsed && "lg:p-2")}>
          <SimpleTooltip
            label={userDisplayName}
            description={userSubtext}
            side="right"
            disabled={!collapsed}
          >
            <NavLink
              to="/settings"
              onClick={onClose}
              aria-label={`Profile settings: ${userDisplayName}`}
              className={cn(
                "rq-zoom-nav flex items-center gap-2.5 rounded-lg border border-border bg-muted/50 p-2.5 text-xs transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:border-[#262626] dark:bg-[#151515] dark:hover:bg-[#1C1C1C]",
                collapsed && "lg:justify-center lg:border-transparent lg:bg-transparent lg:p-2"
              )}
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-border bg-card text-xs font-semibold text-foreground dark:border-[#A78BFA]/40 dark:bg-[#1C1C1C] dark:text-[#A78BFA]">
                {userInitials}
              </div>
              <div className={cn("min-w-0 flex-1", collapsed && "lg:hidden")}>
                <p className="truncate font-semibold text-foreground dark:text-white">
                  {userDisplayName}
                </p>
                <p className="mt-0.5 truncate text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
                  {userSubtext}
                </p>
              </div>
            </NavLink>
          </SimpleTooltip>
        </div>
      </aside>
    </>
  );
}
