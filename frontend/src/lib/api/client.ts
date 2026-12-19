import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * Client tipizzato generato da backend/openapi.json.
 *
 * Tutte le chiamate sono same-origin (/api/v1/...) e includono i cookie di
 * sessione; per le mutazioni il chiamante aggiunge l'header X-CSRFToken.
 * Non contiene logica di dominio né autorizzazione.
 */
export const api = createClient<paths>({
  credentials: "include",
});

export type ApiPaths = paths;
export type { components, operations } from "./schema";
