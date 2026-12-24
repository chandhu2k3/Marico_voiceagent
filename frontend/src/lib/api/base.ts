// Same-origin in hosted builds (Vercel Services routes /api to FastAPI).
// Local development keeps calling the API on port 8000 unless configured.
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  (process.env.NODE_ENV === "production" ? "" : "http://127.0.0.1:8000");

export function websocketBaseUrl(): string {
  if (API_BASE) return API_BASE.replace(/^http/, "ws");
  if (typeof window !== "undefined") {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${window.location.host}`;
  }
  return "ws://127.0.0.1:8000";
}
