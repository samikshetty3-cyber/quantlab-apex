export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? "/api").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  payload: unknown;

  constructor(message: string, status: number, payload?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

/** Map a backend-emitted API path (e.g. /api/v1/...) to a browser-reachable URL. */
export function apiPathUrl(path: string): string {
  if (path.startsWith("/api/")) return `${API_BASE}${path.slice(4)}`;
  return apiUrl(path);
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isForm = init?.body instanceof FormData;
  const response = await fetch(apiUrl(path), {
    ...init,
    cache: "no-store",
    headers: {
      Accept: "application/json",
      ...(init?.body && !isForm ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    let payload: unknown = null;
    try {
      payload = await response.json();
      const detail = (payload as { detail?: unknown }).detail;
      if (typeof detail === "string") {
        message = detail;
      } else if (Array.isArray(detail)) {
        message = detail
          .map((item: { loc?: unknown[]; msg?: string }) => `${(item.loc ?? []).slice(-1)[0] ?? "input"}: ${item.msg ?? "invalid"}`)
          .join("; ");
      } else if (detail) {
        message = JSON.stringify(detail);
      }
    } catch {
      // Keep the HTTP status text when the body is not JSON.
    }
    throw new ApiError(message, response.status, payload);
  }
  return (await response.json()) as T;
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Unexpected error. Check that the API is running on port 8000.";
}
