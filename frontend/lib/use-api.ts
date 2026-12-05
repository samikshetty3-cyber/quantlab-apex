"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { apiFetch, errorMessage } from "@/lib/api";

export interface QueryState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

export function useApi<T>(path: string | null): QueryState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    apiFetch<T>(path, { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(errorMessage(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [path, nonce]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { data, loading, error, reload };
}

export interface MutationState<TBody, TResult> {
  data: TResult | null;
  loading: boolean;
  error: string | null;
  run: (body: TBody) => Promise<TResult | null>;
  reset: () => void;
}

export function useMutation<TBody, TResult>(path: string, method: "POST" | "PUT" = "POST"): MutationState<TBody, TResult> {
  const [data, setData] = useState<TResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(
    async (body: TBody) => {
      setLoading(true);
      setError(null);
      try {
        const result = await apiFetch<TResult>(path, {
          method,
          body: body instanceof FormData ? body : JSON.stringify(body),
        });
        setData(result);
        return result;
      } catch (err) {
        setError(errorMessage(err));
        return null;
      } finally {
        setLoading(false);
      }
    },
    [path, method],
  );

  const reset = useCallback(() => {
    setData(null);
    setError(null);
  }, []);

  return { data, loading, error, run, reset };
}
