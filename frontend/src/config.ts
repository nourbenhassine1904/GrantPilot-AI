/**
 * Central front-end configuration.
 * In development the default "/api" goes through the Vite proxy to FastAPI (vite.config.ts).
 * Set VITE_API_URL to call the backend directly (it must then allow this origin via CORS).
 */
export const config = {
  apiBaseUrl: (import.meta.env.VITE_API_URL as string | undefined) || '/api',
  apiTimeoutMs: 60_000, // /ask runs the agent (several LLM calls), so allow a generous timeout
} as const
