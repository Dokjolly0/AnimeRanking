import createClient from "openapi-fetch";

import { BASE_PATH } from "@/lib/base-path";

import type { paths } from "./schema";

/**
 * Client tipizzato generato da backend/openapi.json.
 *
 * Tutte le chiamate sono same-origin (<basePath>/api/v1/...) e includono i
 * cookie di sessione; per le mutazioni il chiamante aggiunge l'header
 * X-CSRFToken. Non contiene logica di dominio né autorizzazione.
 */
export const api = createClient<paths>({
  ...(BASE_PATH ? { baseUrl: BASE_PATH } : {}),
  credentials: "include",
});

export type ApiPaths = paths;
export type { components, operations } from "./schema";
