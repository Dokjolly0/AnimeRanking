"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { withBasePath } from "@/lib/base-path";

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

function readErrorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const candidate = payload as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return fallback;
}

export function RegisterForm() {
  const searchParams = useSearchParams();
  const [token, setToken] = useState(() => searchParams.get("invite") ?? "");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdUsername, setCreatedUsername] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!token.trim() || !username.trim() || !email.trim() || !password) {
      setError("Compila tutti i campi obbligatori, incluso il codice invito.");
      return;
    }
    setSubmitting(true);
    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch(withBasePath("/api/v1/invites/redeem"), {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          token: token.trim(),
          username: username.trim(),
          email: email.trim(),
          password,
          displayName: displayName.trim(),
        }),
      });
      let payload: unknown = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      if (response.status === 201) {
        const body = payload as { username?: string };
        setCreatedUsername(body?.username ?? username.trim());
        setPassword("");
        return;
      }
      if (response.status === 429) {
        setError("Troppi tentativi: attendi qualche minuto e riprova.");
        return;
      }
      if (response.status === 403) {
        setError(
          readErrorMessage(
            payload,
            "Registrazione tramite invito non attiva o sessione di sicurezza non valida.",
          ),
        );
        return;
      }
      setError(
        readErrorMessage(payload, "Impossibile creare l'account. Controlla i dati e riprova."),
      );
    } catch {
      setError("Impossibile contattare il server. Riprova.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen flex-1 items-center justify-center px-4 py-10 sm:px-6">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-3">
          <span
            aria-hidden="true"
            className="flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-surface-strong font-semibold text-accent-strong"
          >
            AR
          </span>
          <span className="text-lg font-semibold tracking-tight">AnimeRank</span>
        </div>

        <section className="rounded-2xl border border-border bg-surface p-6 shadow-xl sm:p-8">
          <h1 className="text-xl font-semibold tracking-tight">Crea il tuo account con invito</h1>
          <p className="mt-1.5 text-sm leading-6 text-muted">
            La registrazione pubblica è disabilitata: serve un invito monouso creato da chi gestisce questa istanza.
          </p>

          {createdUsername ? (
            <div className="mt-6 space-y-4">
              <div
                role="status"
                className="rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100"
              >
                Account «{createdUsername}» creato. Ora puoi accedere con le tue credenziali.
              </div>
              <Link
                href="/login"
                className="inline-flex h-10 w-full items-center justify-center rounded-lg bg-accent px-4 text-sm font-medium text-accent-contrast hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
              >
                Vai al login
              </Link>
            </div>
          ) : (
            <form onSubmit={(event) => void handleSubmit(event)} className="mt-6 space-y-4" noValidate>
              {error ? (
                <div
                  role="alert"
                  className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100"
                >
                  {error}
                </div>
              ) : null}
              <div>
                <label htmlFor="register-token" className={labelClass}>
                  Codice invito
                </label>
                <input
                  id="register-token"
                  name="token"
                  type="text"
                  autoComplete="off"
                  required
                  value={token}
                  onChange={(event) => setToken(event.target.value)}
                  className={inputClass}
                  placeholder="Token ricevuto dal proprietario"
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="register-username" className={labelClass}>
                    Username
                  </label>
                  <input
                    id="register-username"
                    name="username"
                    type="text"
                    autoComplete="username"
                    required
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="register-display-name" className={labelClass}>
                    Nome visualizzato (facoltativo)
                  </label>
                  <input
                    id="register-display-name"
                    name="displayName"
                    type="text"
                    autoComplete="name"
                    value={displayName}
                    onChange={(event) => setDisplayName(event.target.value)}
                    className={inputClass}
                  />
                </div>
              </div>
              <div>
                <label htmlFor="register-email" className={labelClass}>
                  Email
                </label>
                <input
                  id="register-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="register-password" className={labelClass}>
                  Password
                </label>
                <input
                  id="register-password"
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className={inputClass}
                />
                <p className="mt-1 text-xs text-muted">
                  Almeno 8 caratteri, non troppo comune o simile a username/email.
                </p>
              </div>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Creazione account…" : "Crea account"}
              </Button>
            </form>
          )}

          <p className="mt-6 text-center text-sm text-muted">
            Hai già un account?{" "}
            <Link
              href="/login"
              className="text-accent-strong underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
            >
              Accedi
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
