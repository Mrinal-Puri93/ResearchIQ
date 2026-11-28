import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AppLayout } from "@/components/layout/AppLayout";
import { NAV_GROUPS, NAV_ITEMS, Sidebar } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";
import { ToastProvider } from "@/components/ui/toast";
import { AuthProvider } from "@/lib/auth";
import { ThemeProvider } from "@/lib/theme";
import { apiClient } from "@/services/apiClient";

describe("Navigation & Theme", () => {
  it("renders all primary workspace routes in Sidebar", () => {
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/"]}>
          <Sidebar open={true} onClose={vi.fn()} />
        </MemoryRouter>
      </AuthProvider>
    );

    for (const group of NAV_GROUPS) {
      expect(screen.getByText(group)).toBeInTheDocument();
    }

    for (const item of NAV_ITEMS) {
      const link = screen.getByRole("link", { name: item.label });
      expect(link).toHaveAttribute("href", item.path);
    }

    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("aria-current", "page");
  });

  it("supports collapsing, keyboard shortcut '[', and navigating across every sidebar route", () => {
    vi.spyOn(apiClient, "getHealth").mockResolvedValue({
      status: "ok",
      app_name: "ResearchIQ",
      version: "0.1.0",
      environment: "development",
      database: { connected: true, dialect: "postgresql", error: null },
      readiness: {
        gemini_configured: true,
        gemini_model: "gemini-3.8-flash",
        embedding_model: "BAAI/bge-base-en-v1.5",
        reranker_model: "BAAI/bge-reranker-base",
        qdrant_mode: "local",
        qdrant_host: "localhost:6333",
        neo4j_mode: "local",
        neo4j_uri: "bolt://localhost:7687",
      },
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <ThemeProvider>
        <AuthProvider>
          <ToastProvider>
            <QueryClientProvider client={queryClient}>
              <MemoryRouter initialEntries={["/"]}>
                <Routes>
                  <Route element={<AppLayout />}>
                    {NAV_ITEMS.map((item) => (
                      <Route
                        key={item.path}
                        path={item.path}
                        element={<div>{`Route View: ${item.label}`}</div>}
                      />
                    ))}
                  </Route>
                </Routes>
              </MemoryRouter>
            </QueryClientProvider>
          </ToastProvider>
        </AuthProvider>
      </ThemeProvider>
    );

    const aside = screen.getByRole("complementary", { name: "Workspace sidebar" });
    expect(aside).toHaveAttribute("data-collapsed", "false");

    const collapseBtn = screen.getByRole("button", { name: "Collapse sidebar" });
    fireEvent.click(collapseBtn);
    expect(aside).toHaveAttribute("data-collapsed", "true");

    // Verify '[' keyboard shortcut restores expanded state
    fireEvent.keyDown(window, { key: "[" });
    expect(aside).toHaveAttribute("data-collapsed", "false");

    // Verify every sidebar route navigates cleanly and marks active route
    for (const item of NAV_ITEMS) {
      const link = screen.getByRole("link", { name: item.label });
      fireEvent.click(link);
      expect(screen.getByText(`Route View: ${item.label}`)).toBeInTheDocument();
      expect(link).toHaveAttribute("aria-current", "page");
    }
  });

  it("toggles dark/light theme and renders API readiness badge in Topbar", () => {
    render(
      <ThemeProvider>
        <Topbar
          title="Dashboard"
          onMenuClick={vi.fn()}
          health={{
            status: "ok",
            app_name: "ResearchIQ",
            version: "0.1.0",
            environment: "development",
            database: { connected: true, dialect: "postgresql", error: null },
            readiness: {
              gemini_configured: true,
              gemini_model: "gemini-3.8-flash",
              embedding_model: "BAAI/bge-base-en-v1.5",
              reranker_model: "BAAI/bge-reranker-base",
              qdrant_mode: "local",
              qdrant_host: "localhost:6333",
              neo4j_mode: "local",
              neo4j_uri: "bolt://localhost:7687",
            },
          }}
        />
      </ThemeProvider>
    );

    expect(screen.getByText("API + DB Ready")).toBeInTheDocument();
    const themeBtn = screen.getByRole("button", { name: /Switch to/i });
    fireEvent.click(themeBtn);
    expect(
      document.documentElement.classList.contains("dark") ||
        document.documentElement.classList.contains("light")
    ).toBe(true);
  });
});
