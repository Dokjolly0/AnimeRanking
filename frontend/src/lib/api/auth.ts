/**
 * Helper per gli endpoint JSON di django-allauth headless (login, 2FA, TOTP)
 * e per CSRF/logout. Gli endpoint allauth non sono nello schema OpenAPI
 * generato (vedi docs/development/auth.md): qui sono incapsulati in modo minimale.
 */

const HEADLESS = "/api/v1/auth/browser/v1";

export type AuthOutcome =
  | { status: "ok" }
  | { status: "mfa_required" }
  | { status: "error"; message: string; retryAfterSeconds?: number };

export async function getCsrfToken(): Promise<string> {
  const response = await fetch("/api/v1/auth/csrf", {
    credentials: "include",
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error("Impossibile ottenere il token CSRF.");
  }
  const data = (await response.json()) as { csrfToken?: string };
  if (!data.csrfToken) {
    throw new Error("Token CSRF mancante nella risposta.");
  }
  return data.csrfToken;
}

async function authPost(path: string, payload: Record<string, unknown>): Promise<Response> {
  const token = await getCsrfToken();
  return fetch(`${HEADLESS}${path}`, {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": token,
    },
    body: JSON.stringify(payload),
  });
}

function messageFromStatus(status: number): { message: string; retryAfterSeconds?: number } {
  if (status === 429) {
    return { message: "Troppi tentativi di accesso. Riprova più tardi." };
  }
  if (status === 403) {
    return { message: "Sessione di sicurezza non valida: ricarica la pagina e riprova." };
  }
  return { message: "Credenziali non valide o accesso non riuscito." };
}

export async function loginWithPassword(
  username: string,
  password: string,
): Promise<AuthOutcome> {
  try {
    const response = await authPost("/auth/login", { username, password });
    if (response.status === 200) {
      const body = (await response.json().catch(() => null)) as {
        meta?: { is_authenticated?: boolean };
      } | null;
      if (body?.meta?.is_authenticated) {
        return { status: "ok" };
      }
    }
    if (response.status === 401) {
      const body = (await response.json().catch(() => null)) as {
        data?: { flows?: Array<{ id?: string; is_pending?: boolean }> };
      } | null;
      const pendingMfa = body?.data?.flows?.some(
        (flow) => flow.id === "mfa_authenticate" && flow.is_pending === true,
      );
      if (pendingMfa) {
        return { status: "mfa_required" };
      }
    }
    if (response.status === 429) {
      const retry = Number(response.headers.get("Retry-After"));
      return {
        status: "error",
        message: "Troppi tentativi di accesso. Riprova più tardi.",
        retryAfterSeconds: Number.isFinite(retry) && retry > 0 ? retry : undefined,
      };
    }
    return { status: "error", ...messageFromStatus(response.status) };
  } catch {
    return { status: "error", message: "Impossibile contattare il server. Riprova." };
  }
}

export async function verifyMfaCode(code: string): Promise<AuthOutcome> {
  try {
    const response = await authPost("/auth/2fa/authenticate", { code });
    if (response.status === 200) {
      const body = (await response.json().catch(() => null)) as {
        meta?: { is_authenticated?: boolean };
      } | null;
      if (body?.meta?.is_authenticated) {
        return { status: "ok" };
      }
    }
    if (response.status === 429) {
      const retry = Number(response.headers.get("Retry-After"));
      return {
        status: "error",
        message: "Troppi tentativi. Riprova più tardi.",
        retryAfterSeconds: Number.isFinite(retry) && retry > 0 ? retry : undefined,
      };
    }
    return { status: "error", message: "Codice non valido. Controlla l'app di autenticazione e riprova." };
  } catch {
    return { status: "error", message: "Impossibile contattare il server. Riprova." };
  }
}

async function logoutRequest(path: string): Promise<void> {
  const token = await getCsrfToken();
  await fetch(path, {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": token,
    },
    body: "{}",
  });
}

export async function logoutCurrentSession(): Promise<void> {
  await logoutRequest("/api/v1/auth/logout");
}

export async function logoutAllSessions(): Promise<void> {
  await logoutRequest("/api/v1/auth/logout-all");
}
