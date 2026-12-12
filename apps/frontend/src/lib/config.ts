import "server-only";

/**
 * Runtime (not build-time) configuration, read on the server per request,
 * so the same image works in every environment.
 */
export function serverConfig() {
  return {
    apiInternalUrl: process.env.API_INTERNAL_URL ?? "http://api:8000",
    apiPublicUrl: process.env.API_PUBLIC_URL ?? "http://localhost:8000",
    environment: process.env.STOOP_ENV ?? "local",
  };
}
