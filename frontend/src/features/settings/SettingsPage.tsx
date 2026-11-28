import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LogOut, RefreshCw, ShieldCheck, UserCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button, PrimaryButton } from "@/components/ui/button";
import { CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { SectionHeader } from "@/components/ui/section-header";
import { ErrorState } from "@/components/ui/state-views";
import { LoadingSkeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { useAuth } from "@/lib/auth";
import { useTheme } from "@/lib/theme";
import { apiClient } from "@/services/apiClient";

export function SettingsPage() {
  const queryClient = useQueryClient();
  const { theme, setTheme } = useTheme();
  const { user, login, register, logout } = useAuth();
  const { toast } = useToast();

  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const { data: health, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["health"],
    queryFn: apiClient.getHealth,
    retry: 1,
  });

  const { data: embeddingStatus } = useQuery({
    queryKey: ["embedding-status"],
    queryFn: apiClient.getEmbeddingStatus,
    retry: 1,
  });

  const { data: graphStatus } = useQuery({
    queryKey: ["graph-status"],
    queryFn: apiClient.getGraphStatus,
    retry: 1,
  });

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    try {
      if (authMode === "login") {
        await login(email.trim(), password);
      } else {
        await register(email.trim(), fullName.trim(), password);
      }
      queryClient.invalidateQueries();
      setPassword("");
      toast({
        title: authMode === "login" ? "Signed in" : "Account created",
        description: "Workspace queries and uploads are now scoped to your researcher account.",
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Authentication failed",
        description: err instanceof Error ? err.message : "Could not authenticate",
        variant: "error",
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Workspace Preferences"
        title="Settings & Service Readiness"
        description="Manage optional JWT scoping, Midnight Black or Light appearance, and backend health checks."
      />

      {/* Researcher Account */}
      <GlassCard>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <UserCheck className="h-4 w-4 text-primary" />
            Researcher Account
          </CardTitle>
          <CardDescription>
            Optional personal account scoping via JWT authentication (<code className="font-mono text-xs">/api/v1/auth</code>)
          </CardDescription>
        </CardHeader>
        <CardContent>
          {user ? (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border p-4">
              <div>
                <p className="text-sm font-semibold">{user.full_name}</p>
                <p className="text-xs text-muted-foreground">{user.email}</p>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  logout();
                  queryClient.invalidateQueries();
                  toast({
                    title: "Signed out",
                    description: "Switched back to local workspace session.",
                    variant: "default",
                  });
                }}
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </Button>
            </div>
          ) : (
            <form onSubmit={handleAuthSubmit} className="space-y-3">
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant={authMode === "login" ? "default" : "outline"}
                  onClick={() => setAuthMode("login")}
                >
                  Sign In
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={authMode === "register" ? "default" : "outline"}
                  onClick={() => setAuthMode("register")}
                >
                  Create Account
                </Button>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                {authMode === "register" && (
                  <Input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Full name"
                    required
                    minLength={2}
                  />
                )}
                <Input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="researcher@university.edu"
                  required
                />
                <Input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password (min 8 chars)"
                  required
                  minLength={8}
                />
              </div>
              <PrimaryButton type="submit" disabled={submitting}>
                {submitting
                  ? "Submitting…"
                  : authMode === "login"
                  ? "Sign In"
                  : "Register & Sign In"}
              </PrimaryButton>
            </form>
          )}
        </CardContent>
      </GlassCard>

      {/* Theme Appearance */}
      <GlassCard>
        <CardHeader>
          <CardTitle className="text-base">Appearance</CardTitle>
          <CardDescription>Choose your preferred academic workspace theme</CardDescription>
        </CardHeader>
        <CardContent className="flex gap-3">
          <SimpleTooltip label="Light theme" description="Clean academic high-key light palette">
            <Button
              variant={theme === "light" ? "default" : "outline"}
              onClick={() => setTheme("light")}
            >
              Light Mode
            </Button>
          </SimpleTooltip>
          <SimpleTooltip label="Dark theme" description="Minimal true-black and charcoal palette">
            <Button
              variant={theme === "dark" ? "default" : "outline"}
              onClick={() => setTheme("dark")}
            >
              Dark Mode
            </Button>
          </SimpleTooltip>
        </CardContent>
      </GlassCard>

      {/* Live Infrastructure & Model Readiness */}
      <GlassCard>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-primary" />
              Backend, AI Models & Database Readiness
            </CardTitle>
            <CardDescription>
              Live status reported by <code className="font-mono text-xs">/api/v1/health</code>, Qdrant & Graph services
            </CardDescription>
          </div>
          <SimpleTooltip label="Refresh readiness" description="Re-poll health, Qdrant, and Neo4j status endpoints" side="left">
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </SimpleTooltip>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          {isLoading ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <LoadingSkeleton className="h-12 w-full" />
              <LoadingSkeleton className="h-12 w-full" />
              <LoadingSkeleton className="h-12 w-full" />
              <LoadingSkeleton className="h-12 w-full" />
            </div>
          ) : isError ? (
            <ErrorState
              title="Cannot reach FastAPI backend"
              description={error instanceof Error ? error.message : "Connection refused"}
              onRetry={() => refetch()}
            />
          ) : health ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <SimpleTooltip asChild={false} label="FastAPI Application" description="Core REST + SSE API runtime">
                <div className="rq-zoom-card flex w-full cursor-default items-center justify-between rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]">
                  <span>FastAPI Service</span>
                  <Badge variant="success">v{health.version}</Badge>
                </div>
              </SimpleTooltip>
              <SimpleTooltip asChild={false} label="PostgreSQL Relational Store" description="Stores papers, sections, chunks, conversations, and runs">
                <div className="rq-zoom-card flex w-full cursor-default items-center justify-between rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]">
                  <span>PostgreSQL ({health.database.dialect})</span>
                  <Badge variant={health.database.connected ? "success" : "warning"}>
                    {health.database.connected ? "Connected" : "Not Connected"}
                  </Badge>
                </div>
              </SimpleTooltip>
              <SimpleTooltip asChild={false} label="Gemini Generation Model" description="Drives grounded answers, agents, and optional RAGAS judge">
                <div className="rq-zoom-card flex w-full cursor-default items-center justify-between rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]">
                  <span>Gemini LLM ({health.readiness.gemini_model})</span>
                  <Badge variant={health.readiness.gemini_configured ? "success" : "warning"}>
                    {health.readiness.gemini_configured ? "Configured" : "GEMINI_API_KEY Missing"}
                  </Badge>
                </div>
              </SimpleTooltip>
              <SimpleTooltip asChild={false} label="Qdrant Vector Store" description="Stores dense BGE embeddings for semantic similarity">
                <div className="rq-zoom-card flex w-full cursor-default items-center justify-between rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]">
                  <span>Qdrant ({health.readiness.qdrant_mode})</span>
                  <Badge variant={embeddingStatus?.qdrant_connected ? "success" : "warning"}>
                    {embeddingStatus?.qdrant_connected
                      ? `Connected (${embeddingStatus.points_count} pts)`
                      : health.readiness.qdrant_host}
                  </Badge>
                </div>
              </SimpleTooltip>
              <SimpleTooltip asChild={false} label="Knowledge Graph Backend" description="Stores extracted entity nodes and cross-paper edges">
                <div className="rq-zoom-card flex w-full cursor-default items-center justify-between rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]">
                  <span>Knowledge Graph ({health.readiness.neo4j_mode})</span>
                  <Badge variant={graphStatus?.connected ? "success" : "warning"}>
                    {graphStatus?.connected
                      ? `Connected (${graphStatus.total_nodes} nodes)`
                      : health.readiness.neo4j_uri}
                  </Badge>
                </div>
              </SimpleTooltip>
              <SimpleTooltip asChild={false} label="Retrieval & Reranking Models" description="Bi-encoder embeddings paired with cross-encoder passage reranker">
                <div className="rq-zoom-card flex w-full cursor-default items-center justify-between rounded-lg border bg-card p-3 hover:bg-muted/40 dark:hover:bg-[#161616]">
                  <span>Embeddings & Reranker</span>
                  <span className="truncate font-mono text-xs text-muted-foreground">
                    {health.readiness.embedding_model} / {health.readiness.reranker_model}
                  </span>
                </div>
              </SimpleTooltip>
            </div>
          ) : null}
        </CardContent>
      </GlassCard>
    </div>
  );
}
