import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppLayout } from "@/components/layout/AppLayout";
import { ToastProvider } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AssistantPage } from "@/features/assistant/AssistantPage";
import { ComparePage } from "@/features/compare/ComparePage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { EvaluationPage } from "@/features/evaluation/EvaluationPage";
import { GapsPage } from "@/features/gaps/GapsPage";
import { GraphPage } from "@/features/graph/GraphPage";
import { ClaimsExplorerPage } from "@/features/intelligence/ClaimsExplorerPage";
import { ContradictionsPage } from "@/features/intelligence/ContradictionsPage";
import { ReproducibilityPage } from "@/features/intelligence/ReproducibilityPage";
import { TimelinePage } from "@/features/intelligence/TimelinePage";
import { PaperDetailPage } from "@/features/papers/PaperDetailPage";
import { PapersPage } from "@/features/papers/PapersPage";
import { ReviewPage } from "@/features/review/ReviewPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { WorkspacePage } from "@/features/workspace/WorkspacePage";
import { AuthProvider } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <ToastProvider>
          <TooltipProvider delayDuration={280} skipDelayDuration={100}>
            <QueryClientProvider client={queryClient}>
              <BrowserRouter>
                <Routes>
                  <Route element={<AppLayout />}>
                    <Route path="/" element={<DashboardPage />} />
                    <Route path="/papers" element={<PapersPage />} />
                    <Route path="/papers/:paperId" element={<PaperDetailPage />} />
                    <Route path="/workspace" element={<WorkspacePage />} />
                    <Route path="/assistant" element={<AssistantPage />} />
                    <Route path="/compare" element={<ComparePage />} />
                    <Route path="/claims" element={<ClaimsExplorerPage />} />
                    <Route path="/contradictions" element={<ContradictionsPage />} />
                    <Route path="/timeline" element={<TimelinePage />} />
                    <Route path="/reproducibility" element={<ReproducibilityPage />} />
                    <Route path="/gaps" element={<GapsPage />} />
                    <Route path="/review" element={<ReviewPage />} />
                    <Route path="/graph" element={<GraphPage />} />
                    <Route path="/evaluation" element={<EvaluationPage />} />
                    <Route path="/settings" element={<SettingsPage />} />
                    <Route path="*" element={<Navigate to="/" replace />} />
                  </Route>
                </Routes>
              </BrowserRouter>
            </QueryClientProvider>
          </TooltipProvider>
        </ToastProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
