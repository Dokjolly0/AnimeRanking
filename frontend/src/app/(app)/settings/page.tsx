"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  activateTotp,
  fetchTotpSetup,
  logoutAllSessions,
  type TotpSetupOutcome,
} from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type Me = components["schemas"]["MeResponse"];

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

const STATUS_LABELS: Record<string, string> = {
  ACTIVE: "Attivo",
  SUSPENDED: "Sospeso",
  DELETING: "In eliminazione",
};

export default function SettingsPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [totp, setTotp] = useState<TotpSetupOutcome | null>(null);
  const [totpLoading, setTotpLoading] = useState(true);
  const [totpCode, setTotpCode] = useState("");
  const [totpSubmitting, setTotpSubmitting] = useState(false);
  const [totpError, setTotpError] = useState<string | null>(null);
  const [totpNotice, setTotpNotice] = useState<string | null>(null);

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const [confirmLogoutAll, setConfirmLogoutAll] = useState(false);
  const [loggingOutAll, setLoggingOutAll] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/me")
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 200 && data) {
          setMe(data);
          setLoadError(null);
        } else if (response.status === 401) {
          router.replace("/login");
          return;
        } else {
          setLoadError("Impossibile caricare il profilo. Riprova.");
        }
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setLoadError("Impossibile contattare il server. Riprova.");
        setLoading(false);
      });

    fetchTotpSetup()
      .then((outcome) => {
        if (!active) return;
        setTotp(outcome);
        if (outcome.status === "error") setTotpError(outcome.message);
      })
      .finally(() => {
        if (active) setTotpLoading(false);
      });

    return () => {
      active = false;
    };
  }, [reloadKey, router]);

  async function handleActivateTotp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTotpError(null);
    setTotpNotice(null);
    if (!totpCode.trim()) {
      setTotpError("Inserisci il codice a 6 cifre generato dall'app di autenticazione.");
      return;
    }
    setTotpSubmitting(true);
    const outcome = await activateTotp(totpCode.trim());
    setTotpSubmitting(false);
    if (outcome.status === "ok") {
      setTotp({ status: "enabled" });
      setTotpCode("");
      setTotpNotice("MFA attivata: dal prossimo accesso ti verrà chiesto il codice TOTP.");
      return;
    }
    setTotpError(outcome.status === "error" ? outcome.message : "Impossibile attivare la MFA.");
  }

  async function handleExport() {
    setExporting(true);
    setExportError(null);
    setExportNotice(null);
    try {
      const { data, response } = await api.GET("/api/v1/me/export");
      if (response.status === 200 && data) {
        const blob = new Blob([JSON.stringify(data, null, 2)], {
          type: "application/json;charset=utf-8",
        });
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "animerank-export.json";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        URL.revokeObjectURL(url);
        setExportNotice("Export JSON generato e scaricato.");
      } else if (response.status === 429) {
        setExportError("Hai raggiunto il limite di esportazioni per ora: riprova più tardi.");
      } else if (response.status === 401) {
        router.replace("/login");
      } else {
        setExportError("Impossibile generare l'export. Riprova.");
      }
    } catch {
      setExportError("Impossibile contattare il server. Riprova.");
    } finally {
      setExporting(false);
    }
  }

  async function handleLogoutAll() {
    setLoggingOutAll(true);
    setLogoutError(null);
    try {
      await logoutAllSessions();
      router.replace("/login");
    } catch {
      setLogoutError("Impossibile revocare le sessioni. Riprova.");
      setLoggingOutAll(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-surface" />
        <div className="h-40 animate-pulse rounded-2xl border border-border bg-surface" />
        <div className="h-56 animate-pulse rounded-2xl border border-border bg-surface" />
        <p role="status" className="text-sm text-muted">
          Caricamento delle impostazioni…
        </p>
      </div>
    );
  }

  if (loadError || !me) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Impostazioni non disponibili</h1>
        <p role="alert" className="mt-2 text-sm text-muted">
          {loadError || "Errore imprevisto."}
        </p>
        <Button
          className="mt-4"
          onClick={() => {
            setLoading(true);
            setLoadError(null);
            setReloadKey((key) => key + 1);
          }}
        >
          Riprova
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">Account</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Impostazioni</h1>
        <p className="mt-1.5 text-sm text-muted">
          Profilo, sicurezza degli accessi, portabilità dei dati e gestione delle sessioni.
        </p>
      </header>

      <section aria-labelledby="titolo-profilo" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
        <h2 id="titolo-profilo" className="text-lg font-semibold">
          Profilo
        </h2>
        <p className="mt-1 text-sm text-muted">
          I dati del tuo account. L&apos;email non viene mai mostrata a visitatori o altri utenti.
        </p>
        <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-muted">Username</dt>
            <dd className="mt-0.5 font-medium">{me.username}</dd>
          </div>
          <div>
            <dt className="text-muted">Nome visualizzato</dt>
            <dd className="mt-0.5 font-medium">{me.displayName}</dd>
          </div>
          <div>
            <dt className="text-muted">Email</dt>
            <dd className="mt-0.5 break-all font-medium">{me.email}</dd>
          </div>
          <div>
            <dt className="text-muted">Ruolo</dt>
            <dd className="mt-0.5 font-medium">{me.roleLabel}</dd>
          </div>
          <div>
            <dt className="text-muted">Stato account</dt>
            <dd className="mt-0.5 font-medium">{STATUS_LABELS[me.status] ?? me.status}</dd>
          </div>
          <div>
            <dt className="text-muted">Lingua / Timezone</dt>
            <dd className="mt-0.5 font-medium">
              {me.locale} · {me.timezone}
            </dd>
          </div>
        </dl>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-labelledby="titolo-sicurezza" className="min-w-0 rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-sicurezza" className="text-lg font-semibold">
            Autenticazione a due fattori (MFA)
          </h2>
          <p className="mt-1 text-sm text-muted">
            TOTP obbligatoria per il Super Admin e per l&apos;accesso a Django Admin. Usa un&apos;app di autenticazione
            compatibile (Google Authenticator, Aegis, 1Password, …).
          </p>

          {totpNotice ? (
            <div role="status" className="mt-4 rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100">
              {totpNotice}
            </div>
          ) : null}
          {totpError ? (
            <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
              {totpError}
            </div>
          ) : null}

          {totpLoading ? (
            <p role="status" className="mt-4 text-sm text-muted">
              Verifica stato MFA…
            </p>
          ) : totp?.status === "enabled" ? (
            <div className="mt-4 rounded-xl border border-emerald-400/40 bg-emerald-950/20 p-4">
              <p className="text-sm font-medium text-emerald-100">MFA attiva su questo account.</p>
              <p className="mt-1 text-xs leading-5 text-muted">
                Al prossimo accesso ti verrà chiesto il codice TOTP (o un codice di recupero). Per ripristinare
                l&apos;accesso in caso di smarrimento usa i codici di recupero forniti al momento dell&apos;attivazione.
              </p>
            </div>
          ) : totp?.status === "setup" ? (
            <div className="mt-4 space-y-4">
              <div className="rounded-xl border border-border bg-background/40 p-4">
                <p className="text-sm font-medium">1. Registra il segreto nella tua app</p>
                <p className="mt-2 text-xs leading-5 text-muted">
                  Apri questo link dal dispositivo con l&apos;app di autenticazione oppure inserisci manualmente la
                  chiave segreta (senza spazi):
                </p>
                <a
                  href={totp.totpUrl}
                  className="mt-2 inline-block break-all text-sm text-accent-strong underline underline-offset-4"
                >
                  Apri nell&apos;app TOTP (otpauth://)
                </a>
                <div className="mt-3">
                  <p className="text-xs text-muted">Chiave segreta</p>
                  <code className="mt-1 block max-w-full overflow-x-auto rounded-lg border border-border bg-background px-3 py-2 font-mono text-sm tracking-wider text-foreground">
                    {totp.secret}
                  </code>
                </div>
                <p className="mt-2 text-xs text-muted">
                  Non condividere questa chiave: chi la possiede può generare i codici del tuo account.
                </p>
              </div>
              <form onSubmit={(event) => void handleActivateTotp(event)} className="space-y-3" noValidate>
                <div>
                  <label htmlFor="totp-code" className={labelClass}>
                    2. Conferma con il codice a 6 cifre
                  </label>
                  <input
                    id="totp-code"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    placeholder="123456"
                    value={totpCode}
                    onChange={(event) => setTotpCode(event.target.value)}
                    className={inputClass}
                  />
                </div>
                <Button type="submit" disabled={totpSubmitting}>
                  {totpSubmitting ? "Attivazione…" : "Attiva MFA"}
                </Button>
              </form>
            </div>
          ) : (
            <p className="mt-4 text-sm text-muted">
              Stato MFA non disponibile. Ricarica la pagina per ritentare la configurazione.
            </p>
          )}
        </section>

        <div className="min-w-0 space-y-6">
          <section aria-labelledby="titolo-dati" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
            <h2 id="titolo-dati" className="text-lg font-semibold">
              I tuoi dati
            </h2>
            <p className="mt-1 text-sm text-muted">
              Scarica un export JSON versionato di tutto ciò che appartiene al tuo account: liste, stati, progressi,
              voti, preferiti, note, date e mapping esterni consentiti. Non include credenziali, token o dati altrui.
            </p>
            {exportNotice ? (
              <div role="status" className="mt-4 rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100">
                {exportNotice}
              </div>
            ) : null}
            {exportError ? (
              <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
                {exportError}
              </div>
            ) : null}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button variant="secondary" onClick={() => void handleExport()} disabled={exporting}>
                {exporting ? "Generazione export…" : "Scarica export JSON"}
              </Button>
              <p className="text-xs text-muted">Limite: 10 export/ora · L&apos;export non sostituisce il backup server.</p>
            </div>
          </section>

          <section aria-labelledby="titolo-sessioni" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
            <h2 id="titolo-sessioni" className="text-lg font-semibold">
              Sessioni e dispositivi
            </h2>
            <p className="mt-1 text-sm text-muted">
              &ldquo;Esci&rdquo; nella barra laterale chiude solo questa sessione. Da qui puoi revocare tutte le sessioni
              aperte su tutti i dispositivi.
            </p>
            {logoutError ? (
              <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
                {logoutError}
              </div>
            ) : null}
            {!confirmLogoutAll ? (
              <Button
                variant="secondary"
                className="mt-4"
                onClick={() => setConfirmLogoutAll(true)}
                disabled={loggingOutAll}
              >
                Esci da tutti i dispositivi
              </Button>
            ) : (
              <div className="mt-4 rounded-xl border border-red-400/40 bg-red-950/30 p-4">
                <p className="text-sm text-red-100">
                  Verranno chiuse tutte le sessioni, inclusa questa. Dovrai accedere di nuovo su ogni dispositivo.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleLogoutAll()}
                    disabled={loggingOutAll}
                  >
                    {loggingOutAll ? "Revoca in corso…" : "Confermi: esci da tutti"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setConfirmLogoutAll(false)}
                    disabled={loggingOutAll}
                  >
                    Annulla
                  </Button>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
