import "server-only";

/**
 * Runtime (not build-time) configuration, read on the server per request,
 * so the same image works in every environment.
 *
 * Mock mode (fixtures from src/mocks instead of the API):
 *  - NEXT_PUBLIC_MOCK_API=true  → always mock
 *  - NEXT_PUBLIC_MOCK_API=false → never mock
 *  - unset → mock only in development when API_INTERNAL_URL is unset (plain `pnpm dev`)
 * Read with bracket access so Next does not inline the value at build time.
 */
export function serverConfig() {
  const env = process.env;
  const mockFlag = env["NEXT_PUBLIC_MOCK_API"];
  const apiInternalUrlSet = Boolean(env["API_INTERNAL_URL"]);
  const mockMode =
    mockFlag === "true" ||
    (mockFlag !== "false" && env.NODE_ENV !== "production" && !apiInternalUrlSet);

  return {
    apiInternalUrl: (env["API_INTERNAL_URL"] ?? "http://api:8000").replace(/\/+$/, ""),
    apiPublicUrl: env["API_PUBLIC_URL"] ?? "http://localhost:8000",
    environment: env["ZEUS_ENV"] ?? "local",
    mockMode,
  };
}
