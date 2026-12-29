const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");

export class ApiRequestError extends Error {
  constructor(message: string, readonly code?: string, readonly status?: number) {
    super(message);
    this.name = "ApiRequestError";
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = localStorage.getItem("red_cinemas_token");
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail: unknown = body?.detail;
    if (typeof detail === "string") {
      throw new ApiRequestError(detail, undefined, response.status);
    }
    if (detail && typeof detail === "object") {
      const error = detail as { code?: unknown; message?: unknown };
      throw new ApiRequestError(
        typeof error.message === "string" ? error.message : "The request could not be completed.",
        typeof error.code === "string" ? error.code : undefined,
        response.status,
      );
    }
    throw new ApiRequestError("The request could not be completed.", undefined, response.status);
  }
  return body as T;
}
