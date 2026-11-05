"use client";

// The interface never talks to Neo4j: every call goes to the FastAPI backend through /api.
export const API = "/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function getToken(): string | null {
  try {
    return window.localStorage.getItem("bp.token");
  } catch {
    return null;
  }
}

function detail(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => (x && typeof x === "object" && "msg" in x ? String(x.msg) : String(x))).join(", ");
    if (d && typeof d === "object" && "message" in d) return String((d as { message: string }).message);
  }
  return `Request failed (${status})`;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  const res = await fetch(`${API}${path}`, { ...init, headers, body, cache: "no-store" });
  if (!res.ok) {
    let payload: unknown = null;
    try {
      payload = await res.json();
    } catch {
      /* not json */
    }
    if (res.status === 401 && token) {
      try {
        window.localStorage.removeItem("bp.token");
        window.localStorage.removeItem("bp.user");
      } catch {
        /* ignore */
      }
    }
    throw new ApiError(res.status, detail(payload, res.status));
  }
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) return (await res.json()) as T;
  return (await res.blob()) as unknown as T;
}

export async function download(path: string, filename: string, method = "GET") {
  const blob = await api<Blob>(path, { method });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function bpidFromScan(text: string): string | null {
  const t = text.trim();
  const m = t.match(/\/p\/([^/?#\s]+)/);
  if (m) return decodeURIComponent(m[1]);
  if (/^BP-[\w-]+$/i.test(t)) return t.toUpperCase();
  return null;
}
