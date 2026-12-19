/**
 * Prefisso pubblico opzionale dell'app (es. "/anime-ranking" quando è ospitata
 * sotto un sottopercorso dello stesso dominio). Vuoto = radice del dominio.
 *
 * Next.js applica automaticamente `basePath` a Link, router e asset; le
 * chiamate `fetch` dirette e il client OpenAPI devono invece usare questi
 * helper perché non vengono prefissate dal framework.
 */
export const BASE_PATH = (process.env.NEXT_PUBLIC_BASE_PATH ?? "").replace(/\/+$/, "");

export function withBasePath(path: string): string {
  if (!BASE_PATH) return path;
  if (path === BASE_PATH || path.startsWith(`${BASE_PATH}/`)) return path;
  return `${BASE_PATH}${path.startsWith("/") ? path : `/${path}`}`;
}

export function stripBasePath(path: string): string {
  if (!BASE_PATH) return path;
  if (path === BASE_PATH) return "/";
  if (path.startsWith(`${BASE_PATH}/`)) {
    return path.slice(BASE_PATH.length) || "/";
  }
  return path;
}
