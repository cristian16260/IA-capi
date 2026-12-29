import type { CartSummary, ChatResponse, HealthResponse, Product } from "./types";

const API_BASE = "/api";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => requestJson<HealthResponse>("/health"),
  listCatalog: (q = "") =>
    requestJson<Product[]>(`/catalog${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  switchCatalogSource: (source: "excel" | "database") =>
    requestJson<{ catalog_source: string; product_count: number }>("/catalog/source", {
      method: "POST",
      body: JSON.stringify({ source }),
    }),
  reloadCatalog: () =>
    requestJson<{ source: string; product_count: number }>("/catalog/reload", {
      method: "POST",
    }),
  getCart: (sessionId: string) => requestJson<CartSummary>(`/cart/${sessionId}`),
  updateCartItem: (sessionId: string, productId: string, quantity: number) =>
    requestJson<CartSummary>(`/cart/${sessionId}/items`, {
      method: "POST",
      body: JSON.stringify({ product_id: productId, quantity }),
    }),
  clearCart: (sessionId: string) =>
    requestJson<CartSummary>(`/cart/${sessionId}`, { method: "DELETE" }),
  confirmCart: (sessionId: string) =>
    requestJson<CartSummary>(`/cart/${sessionId}/confirm`, { method: "POST" }),
  sendChat: (sessionId: string, message: string, voice: boolean) =>
    requestJson<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, message, voice }),
    }),
};
