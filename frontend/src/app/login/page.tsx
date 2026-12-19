"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { loginWithPassword, verifyMfaCode } from "@/lib/api/auth";
import { BASE_PATH, stripBasePath, withBasePath } from "@/lib/base-path";

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

type NextTarget = { kind: "app"; path: string } | { kind: "full"; url: string };

function safeNextTarget(): NextTarget {
  if (typeof window === "undefined") return { kind: "app", path: "/" };
  const candidate = new URLSearchParams(window.location.search).get("next") || "/";
  if (!candidate.startsWith("/") || candidate.startsWith("//")) {
    return { kind: "app", path: "/" };
  }
  const adminPrefix = `${BASE_PATH}/admin`;
  const isAdminPath =
    candidate === adminPrefix ||
    candidate.startsWith(`${adminPrefix}/`) ||
    candidate === "/admin" ||
    candidate.startsWith("/admin/");
  if (isAdminPath) {
    // Django Admin è fuori dal router di Next: serve una navigazione completa
    // del browser, con il prefisso pubblico una sola volta.
    const adminPath = candidate.startsWith("/admin") ? candidate : stripBasePath(candidate);
    return { kind: "full", url: withBasePath(adminPath) };
  }
  return { kind: "app", path: stripBasePath(candidate) };
}

function redirectAfterAuth(router: ReturnType<typeof useRouter>): void {
  const target = safeNextTarget();
  if (target.kind === "full") {
    window.location.assign(target.url);
    return;
  }
  router.replace(target.path);
}

export default function LoginPage() {
  const router = useRouter();
  const [step, setStep] = useState<"credentials" | "mfa">("credentials");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/me")
      .then(({ response }) => {
        if (active && response.status === 200) {
          redirectAfterAuth(router);
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [router]);

  async function handleCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!username.trim() || !password) {
      setError("Inserisci username e password.");
      return;
    }
    setSubmitting(true);
    const outcome = await loginWithPassword(username.trim(), password);
    setSubmitting(false);
    if (outcome.status === "ok") {
      redirectAfterAuth(router);
      return;
    }
    if (outcome.status === "mfa_required") {
      setStep("mfa");
      setCode("");
      setPassword("");
      return;
    }
    const retry = outcome.retryAfterSeconds ? ` (riprova tra ${outcome.retryAfterSeconds} secondi)` : "";
    setError(`${outcome.message}${retry}`);
  }

  async function handleMfa(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!code.trim()) {
      setError("Inserisci il codice di verifica.");
      return;
    }
    setSubmitting(true);
    const outcome = await verifyMfaCode(code.trim());
    setSubmitting(false);
    if (outcome.status === "ok") {
      redirectAfterAuth(router);
      return;
    }
    if (outcome.status === "error") {
      const retry = outcome.retryAfterSeconds ? ` (riprova tra ${outcome.retryAfterSeconds} secondi)` : "";
      setError(`${outcome.message}${retry}`);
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
          <h1 className="text-xl font-semibold tracking-tight">
            {step === "credentials" ? "Accedi al tuo tracker" : "Verifica in due passaggi"}
          </h1>
          <p className="mt-1.5 text-sm leading-6 text-muted">
            {step === "credentials"
              ? "Accesso riservato: usa le credenziali del tuo account personale."
              : "Inserisci il codice a 6 cifre dalla tua app di autenticazione oppure un codice di recupero."}
          </p>

          {error ? (
            <div
              role="alert"
              className="mt-5 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100"
            >
              {error}
            </div>
          ) : null}

          {step === "credentials" ? (
            <form onSubmit={(event) => void handleCredentials(event)} className="mt-6 space-y-4" noValidate>
              <div>
                <label htmlFor="username" className={labelClass}>
                  Username
                </label>
                <input
                  id="username"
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
                <label htmlFor="password" className={labelClass}>
                  Password
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className={inputClass}
                />
              </div>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Accesso in corso…" : "Accedi"}
              </Button>
            </form>
          ) : (
            <form onSubmit={(event) => void handleMfa(event)} className="mt-6 space-y-4" noValidate>
              <div>
                <label htmlFor="mfa-code" className={labelClass}>
                  Codice di verifica
                </label>
                <input
                  id="mfa-code"
                  name="code"
                  type="text"
                  inputMode="text"
                  autoComplete="one-time-code"
                  required
                  value={code}
                  onChange={(event) => setCode(event.target.value)}
                  className={inputClass}
                  placeholder="123456"
                />
              </div>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Verifica in corso…" : "Verifica e accedi"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                className="w-full"
                disabled={submitting}
                onClick={() => {
                  setStep("credentials");
                  setCode("");
                  setError(null);
                }}
              >
                Usa un altro account
              </Button>
            </form>
          )}
        </section>

        <p className="mt-6 text-center text-xs leading-5 text-muted">
          Registrazione pubblica disabilitata · dati privati per impostazione predefinita.
        </p>
      </div>
    </main>
  );
}
