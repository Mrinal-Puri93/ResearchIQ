import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiClient, setStoredToken } from "@/services/apiClient";

describe("apiClient integration", () => {
  afterEach(() => {
    setStoredToken(null);
    vi.restoreAllMocks();
  });

  it("attaches Bearer JWT header when token is stored", async () => {
    setStoredToken("jwt-token-123");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    await apiClient.listPapers({ search: "attention" });

    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [, init] = fetchSpy.mock.calls[0];
    expect((init?.headers as Record<string, string>)["Authorization"]).toBe("Bearer jwt-token-123");
  });

  it("parses structured backend error JSON into ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "rate_limit_exceeded",
            message: "Too many requests",
          },
        }),
        {
          status: 429,
          headers: { "Content-Type": "application/json" },
        }
      )
    );

    await expect(apiClient.getDashboardSummary()).rejects.toMatchObject<Partial<ApiError>>({
      status: 429,
      code: "rate_limit_exceeded",
      message: "Too many requests",
    });
  });

  it("parses SSE error events and detects unexpected stream termination", async () => {
    const encoder = new TextEncoder();
    const sseBody = new ReadableStream({
      start(controller) {
        controller.enqueue(
          encoder.encode(
            'event: stage\ndata: {"stage":"retrieving","label":"Retrieving"}\n\n' +
              'event: error\ndata: {"error_code":"llm_temporarily_unavailable","message":"The AI model is temporarily unavailable."}\n\n'
          )
        );
        controller.close();
      },
    });

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(sseBody, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    const onError = vi.fn();
    await apiClient.streamRagQuery({ query: "test query" }, { onError });
    expect(onError).toHaveBeenCalledWith(
      "The AI model is temporarily unavailable.",
      "llm_temporarily_unavailable"
    );

    // Silent close without done or error triggers stream_interrupted fallback error
    const silentStream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode('event: stage\ndata: {"stage":"generating","label":"..."}\n\n'));
        controller.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(silentStream, { status: 200, headers: { "Content-Type": "text/event-stream" } })
    );

    const onSilentError = vi.fn();
    await apiClient.streamRagQuery({ query: "test query" }, { onError: onSilentError });
    expect(onSilentError).toHaveBeenCalledWith(expect.any(String), "stream_interrupted");
  });
});
