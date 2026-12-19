"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  activateTotp,
  fetchTotpSetup,
  getCsrfToken,
  logoutAllSessions,
  type TotpSetupOutcome,
} from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";
import { withBasePath } from "@/lib/base-path";

type Me = components["schemas"]["MeResponse"];
type ImportPreviewOut = components["schemas"]["ImportPreviewOut"];
type ImportCommitOut = components["schemas"]["ImportCommitOut"];
type PrivacyOut = components["schemas"]["PrivacyOut"];
type PrivacyUpdateRequest = components["schemas"]["PrivacyUpdateRequest"];
type VisibilityValue = "PRIVATE" | "FRIENDS" | "PUBLIC";
type ConflictStrategy = "keep_local" | "overwrite" | "manual";

const PRIVACY_VISIBILITY_FIELDS: Array<{
  key:
    | "profileVisibility"
    | "ratingsVisibility"
    | "listsVisibility"
    | "watchlistVisibility"
    | "statsVisibility"
    | "reviewsVisibility"
    | "rankingsVisibility";
  label: string;
  hint: string;
}> = [
  { key: "profileVisibility", label: "Profilo", hint: "Nome visualizzato e avatar" },
  { key: "ratingsVisibility", label: "Voti individuali", hint: "Voto personale per titolo" },
  { key: "listsVisibility", label: "Liste e stati", hint: "Completati, in visione, pausa, abbandonati" },
  { key: "watchlistVisibility", label: "Watchlist", hint: "Titoli da guardare" },
  { key: "statsVisibility", label: "Statistiche", hint: "Aggregati personali" },
  { key: "reviewsVisibility", label: "Recensioni", hint: "Testi delle recensioni" },
  { key: "rankingsVisibility", label: "Ranking e collezioni", hint: "Collezioni manuali e dinamiche" },
];

const PRIVACY_VISIBILITY_OPTIONS: Array<{ value: VisibilityValue; label: string }> = [
  { value: "PRIVATE", label: "Privato (solo io)" },
  { value: "FRIENDS", label: "Amici accettati" },
  { value: "PUBLIC", label: "Utenti autenticati" },
];

const IMPORT_CATEGORY_LABELS: Record<string, string> = {
  new: "Nuovo",
  duplicate: "Duplicato",
  conflict: "Conflitto",
  unmatched: "Non associato",
  invalid: "Non valido",
};

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

function extractErrorMessage(error: unknown): string | null {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return null;
}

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

  const [privacy, setPrivacy] = useState<PrivacyOut | null>(null);
  const [privacyDrafts, setPrivacyDrafts] = useState<{
    profileVisibility: VisibilityValue;
    ratingsVisibility: VisibilityValue;
    listsVisibility: VisibilityValue;
    watchlistVisibility: VisibilityValue;
    statsVisibility: VisibilityValue;
    reviewsVisibility: VisibilityValue;
    rankingsVisibility: VisibilityValue;
    profileSearchable: boolean;
    aggregateContribution: boolean;
  } | null>(null);
  const [privacySaving, setPrivacySaving] = useState(false);
  const [privacyError, setPrivacyError] = useState<string | null>(null);
  const [privacyNotice, setPrivacyNotice] = useState<string | null>(null);

  const [totp, setTotp] = useState<TotpSetupOutcome | null>(null);
  const [totpLoading, setTotpLoading] = useState(true);
  const [totpCode, setTotpCode] = useState("");
  const [totpSubmitting, setTotpSubmitting] = useState(false);
  const [totpError, setTotpError] = useState<string | null>(null);
  const [totpNotice, setTotpNotice] = useState<string | null>(null);

  const [exporting, setExporting] = useState(false);
  const [exportingCsv, setExportingCsv] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const [importFile, setImportFile] = useState<File | null>(null);
  const [importInputKey, setImportInputKey] = useState(0);
  const [conflictStrategy, setConflictStrategy] = useState<ConflictStrategy>("keep_local");
  const [importPreview, setImportPreview] = useState<ImportPreviewOut | null>(null);
  const [importResult, setImportResult] = useState<ImportCommitOut | null>(null);
  const [importResolutions, setImportResolutions] = useState<Record<string, string>>({});
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [importNotice, setImportNotice] = useState<string | null>(null);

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

    api
      .GET("/api/v1/me/privacy")
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 200 && data) {
          setPrivacy(data);
          setPrivacyDrafts({
            profileVisibility: data.profileVisibility as VisibilityValue,
            ratingsVisibility: data.ratingsVisibility as VisibilityValue,
            listsVisibility: data.listsVisibility as VisibilityValue,
            watchlistVisibility: data.watchlistVisibility as VisibilityValue,
            statsVisibility: data.statsVisibility as VisibilityValue,
            reviewsVisibility: data.reviewsVisibility as VisibilityValue,
            rankingsVisibility: data.rankingsVisibility as VisibilityValue,
            profileSearchable: data.profileSearchable,
            aggregateContribution: data.aggregateContribution,
          });
          setPrivacyError(null);
        } else if (response.status !== 401) {
          setPrivacyError("Impossibile caricare le impostazioni privacy. Riprova.");
        }
      })
      .catch(() => {
        if (active) setPrivacyError("Impossibile contattare il server. Riprova.");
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

  async function handleExportCsv() {
    setExportingCsv(true);
    setExportError(null);
    setExportNotice(null);
    try {
      const response = await fetch(withBasePath("/api/v1/me/export/csv"), {
        credentials: "include",
        cache: "no-store",
      });
      if (response.status === 200) {
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "animerank-export.csv";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        URL.revokeObjectURL(url);
        setExportNotice("Export CSV generato e scaricato.");
      } else if (response.status === 429) {
        setExportError("Hai raggiunto il limite di esportazioni per ora: riprova più tardi.");
      } else if (response.status === 401) {
        router.replace("/login");
      } else {
        setExportError("Impossibile generare l'export CSV. Riprova.");
      }
    } catch {
      setExportError("Impossibile contattare il server. Riprova.");
    } finally {
      setExportingCsv(false);
    }
  }

  async function readApiError(response: Response, fallback: string): Promise<string> {
    try {
      const body = (await response.json()) as { error?: { message?: unknown } };
      if (typeof body.error?.message === "string") return body.error.message;
    } catch {
      // Risposta non JSON: usa il messaggio generico.
    }
    return fallback;
  }

  async function handleImportPreview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setImportError(null);
    setImportNotice(null);
    setImportResult(null);
    if (!importFile) {
      setImportError("Seleziona un file JSON o CSV da importare.");
      return;
    }
    setImporting(true);
    try {
      const csrfToken = await getCsrfToken();
      const formData = new FormData();
      formData.append("file", importFile);
      formData.append("conflictStrategy", conflictStrategy);
      const response = await fetch(withBasePath("/api/v1/imports/preview"), {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRFToken": csrfToken },
        body: formData,
      });
      if (response.status === 201) {
        const preview = (await response.json()) as ImportPreviewOut;
        setImportPreview(preview);
        const initialResolutions: Record<string, string> = {};
        for (const row of preview.rows) {
          if (row.category === "conflict") initialResolutions[String(row.row)] = "keep_local";
        }
        setImportResolutions(initialResolutions);
      } else if (response.status === 401) {
        router.replace("/login");
      } else if (response.status === 429) {
        setImportError("Troppe richieste: attendi qualche secondo e riprova.");
      } else if (response.status === 400 || response.status === 422) {
        setImportError(await readApiError(response, "File o strategia non validi."));
      } else {
        setImportError("Impossibile generare l'anteprima di importazione. Riprova.");
      }
    } catch {
      setImportError("Impossibile contattare il server. Riprova.");
    } finally {
      setImporting(false);
    }
  }

  async function handleImportCommit() {
    if (!importPreview) return;
    setImporting(true);
    setImportError(null);
    setImportNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const body: { resolutions?: Record<string, string> } = {};
      if (importPreview.conflictStrategy === "manual") {
        body.resolutions = importResolutions;
      }
      const response = await fetch(withBasePath(`/api/v1/imports/${importPreview.id}/commit`), {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify(body),
      });
      if (response.status === 200) {
        const result = (await response.json()) as ImportCommitOut;
        setImportResult(result);
        setImportPreview(null);
        setImportFile(null);
        setImportInputKey((key) => key + 1);
        setImportNotice("Importazione completata.");
      } else if (response.status === 401) {
        router.replace("/login");
      } else if (response.status === 429) {
        setImportError("Troppe richieste: attendi qualche secondo e riprova.");
      } else if (response.status === 400 || response.status === 404 || response.status === 409) {
        setImportError(await readApiError(response, "Impossibile confermare l'importazione."));
      } else {
        setImportError("Impossibile confermare l'importazione. Riprova.");
      }
    } catch {
      setImportError("Impossibile contattare il server. Riprova.");
    } finally {
      setImporting(false);
    }
  }

  async function handleSavePrivacy() {
    if (!privacyDrafts) return;
    setPrivacySaving(true);
    setPrivacyError(null);
    setPrivacyNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const payload: PrivacyUpdateRequest = {
        profileVisibility: privacyDrafts.profileVisibility,
        ratingsVisibility: privacyDrafts.ratingsVisibility,
        listsVisibility: privacyDrafts.listsVisibility,
        watchlistVisibility: privacyDrafts.watchlistVisibility,
        statsVisibility: privacyDrafts.statsVisibility,
        reviewsVisibility: privacyDrafts.reviewsVisibility,
        rankingsVisibility: privacyDrafts.rankingsVisibility,
        profileSearchable: privacyDrafts.profileSearchable,
        aggregateContribution: privacyDrafts.aggregateContribution,
      };
      const { data, response, error } = await api.PATCH("/api/v1/me/privacy", {
        body: payload,
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 200 && data) {
        setPrivacy(data);
        setPrivacyNotice("Impostazioni privacy salvate.");
        return;
      }
      if (response.status === 401) {
        router.replace("/login");
        return;
      }
      setPrivacyError(
        response.status === 400
          ? extractErrorMessage(error) ?? "Impostazioni privacy non valide."
          : response.status === 429
            ? "Troppe richieste: attendi qualche secondo e riprova."
            : "Impossibile salvare le impostazioni privacy. Riprova.",
      );
    } catch {
      setPrivacyError("Impossibile contattare il server. Riprova.");
    } finally {
      setPrivacySaving(false);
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
              Scarica un export JSON versionato oppure CSV UTF-8 leggibile di tutto ciò che appartiene al tuo account: liste, stati, progressi,
              voti, preferiti, note, date e mapping esterni consentiti. Il CSV neutralizza le formule nei campi testuali. Non include credenziali, token o dati altrui.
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
              <Button variant="secondary" onClick={() => void handleExportCsv()} disabled={exportingCsv}>
                {exportingCsv ? "Generazione CSV…" : "Scarica export CSV"}
              </Button>
              <p className="text-xs text-muted">Limite: 10 export/ora · L&apos;export non sostituisce il backup server.</p>
            </div>
          </section>

          <section aria-labelledby="titolo-importa-dati" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
            <h2 id="titolo-importa-dati" className="text-lg font-semibold">
              Importa dati
            </h2>
            <p className="mt-1 text-sm text-muted">
              Importa un tuo export JSON AnimeRank o un CSV con almeno la colonna <code>title</code>. L&apos;associazione avviene per ID esterno documentato oppure per titolo/anno/formato non ambiguo; nessuna corrispondenza incerta viene unita automaticamente. Prima l&apos;anteprima mostra i conteggi, poi confermi tu.
            </p>
            {importNotice ? (
              <div role="status" className="mt-4 rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100">
                {importNotice}
              </div>
            ) : null}
            {importError ? (
              <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
                {importError}
              </div>
            ) : null}
            <form onSubmit={(event) => void handleImportPreview(event)} className="mt-4 space-y-4" noValidate>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="import-file" className={labelClass}>
                    File JSON o CSV
                  </label>
                  <input
                    key={importInputKey}
                    id="import-file"
                    type="file"
                    accept=".json,.csv,application/json,text/csv"
                    onChange={(event) => setImportFile(event.target.files?.[0] ?? null)}
                    className="block w-full text-sm text-muted file:mr-3 file:rounded-lg file:border file:border-border file:bg-surface-strong file:px-3 file:py-2 file:text-sm file:font-medium file:text-foreground hover:file:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  />
                </div>
                <div>
                  <label htmlFor="import-strategy" className={labelClass}>
                    Strategia per i conflitti
                  </label>
                  <select
                    id="import-strategy"
                    value={conflictStrategy}
                    onChange={(event) => setConflictStrategy(event.target.value as ConflictStrategy)}
                    className={inputClass}
                  >
                    <option value="keep_local">Conserva locale (default)</option>
                    <option value="overwrite">Sovrascrivi con i dati importati</option>
                    <option value="manual">Seleziona manualmente per riga</option>
                  </select>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button type="submit" disabled={importing}>
                  {importing ? "Analisi in corso…" : "Anteprima importazione"}
                </Button>
                <p className="text-xs text-muted">Dimensione massima 2 MB · massimo 5000 righe · file temporanei mai salvati su disco.</p>
              </div>
            </form>

            {importPreview ? (
              <div className="mt-5 rounded-xl border border-border bg-background/40 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold">Risultato anteprima</h3>
                    <p className="mt-0.5 text-xs text-muted">
                      {importPreview.filename} · {importPreview.sourceFormat} · strategia{" "}
                      {importPreview.conflictStrategy === "keep_local"
                        ? "conserva locale"
                        : importPreview.conflictStrategy === "overwrite"
                          ? "sovrascrivi"
                          : "manuale"}
                    </p>
                  </div>
                  <p className="text-sm text-muted">
                    {importPreview.counts.total} righe totali
                  </p>
                </div>
                <ul className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-5" aria-label="Conteggi anteprima">
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Nuovi</span>
                    <span className="text-lg font-semibold tabular-nums">{importPreview.counts.new}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Duplicati</span>
                    <span className="text-lg font-semibold tabular-nums">{importPreview.counts.duplicates}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Conflitti</span>
                    <span className="text-lg font-semibold tabular-nums">{importPreview.counts.conflicts}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Non associati</span>
                    <span className="text-lg font-semibold tabular-nums">{importPreview.counts.unmatched}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Non validi</span>
                    <span className="text-lg font-semibold tabular-nums">{importPreview.counts.invalid}</span>
                  </li>
                </ul>

                {importPreview.conflictStrategy === "manual" &&
                importPreview.rows.some((row) => row.category === "conflict") ? (
                  <div className="mt-4">
                    <h4 className="text-sm font-semibold">Scelta manuale per i conflitti</h4>
                    <ul className="mt-2 space-y-2">
                      {importPreview.rows
                        .filter((row) => row.category === "conflict")
                        .map((row) => (
                          <li
                            key={row.row}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-sm"
                          >
                            <span>
                              Riga {row.row}: <span className="font-medium">{row.title}</span>
                              {row.animeTitle ? ` → ${row.animeTitle}` : ""}
                            </span>
                            <label className="inline-flex items-center gap-2 text-xs">
                              <span>Scelta</span>
                              <select
                                aria-label={`Scelta riga ${row.row}`}
                                value={importResolutions[String(row.row)] ?? "keep_local"}
                                onChange={(event) =>
                                  setImportResolutions((previous) => ({
                                    ...previous,
                                    [String(row.row)]: event.target.value,
                                  }))
                                }
                                className="rounded-lg border border-border bg-background px-2 py-1 text-sm text-foreground"
                              >
                                <option value="keep_local">Conserva locale</option>
                                <option value="overwrite">Sovrascrivi</option>
                              </select>
                            </label>
                          </li>
                        ))}
                    </ul>
                  </div>
                ) : null}

                {importPreview.rows.some((row) => row.category !== "new" && row.category !== "duplicate") ? (
                  <details className="mt-4">
                    <summary className="cursor-pointer text-sm text-muted hover:text-foreground">
                      Dettaglio righe con conflitti, non associati o errori
                    </summary>
                    <ul className="mt-2 max-h-64 space-y-1.5 overflow-y-auto text-sm">
                      {importPreview.rows
                        .filter((row) => row.category !== "new" && row.category !== "duplicate")
                        .slice(0, 100)
                        .map((row) => (
                          <li key={row.row} className="rounded-lg border border-border px-3 py-2">
                            <span className="font-medium">Riga {row.row}: {row.title}</span>{" "}
                            <span className="text-muted">
                              [{IMPORT_CATEGORY_LABELS[row.category] ?? row.category}]
                              {row.reason ? ` ${row.reason}` : ""}
                            </span>
                          </li>
                        ))}
                    </ul>
                  </details>
                ) : null}

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <Button variant="secondary" onClick={() => void handleImportCommit()} disabled={importing}>
                    {importing ? "Importazione in corso…" : "Conferma importazione"}
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setImportPreview(null);
                      setImportResolutions({});
                    }}
                    disabled={importing}
                  >
                    Annulla anteprima
                  </Button>
                </div>
              </div>
            ) : null}

            {importResult ? (
              <div className="mt-5 rounded-xl border border-border bg-background/40 p-4" aria-live="polite">
                <h3 className="text-base font-semibold">Importazione confermata</h3>
                <ul className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4" aria-label="Conteggi importazione">
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Creati</span>
                    <span className="text-lg font-semibold tabular-nums">{importResult.result.counts.created}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Aggiornati</span>
                    <span className="text-lg font-semibold tabular-nums">{importResult.result.counts.updated}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Conservati</span>
                    <span className="text-lg font-semibold tabular-nums">{importResult.result.counts.keptLocal}</span>
                  </li>
                  <li className="rounded-lg border border-border px-2.5 py-2">
                    <span className="block text-xs text-muted">Errori</span>
                    <span className="text-lg font-semibold tabular-nums">{importResult.result.counts.errors}</span>
                  </li>
                </ul>
                <p className="mt-2 text-xs text-muted">
                  Duplicati ignorati: {importResult.result.counts.duplicates} · non associati saltati:{" "}
                  {importResult.result.counts.skippedUnmatched} · righe non valide saltate:{" "}
                  {importResult.result.counts.skippedInvalid}
                </p>
                {importResult.result.errors.length > 0 ? (
                  <ul className="mt-3 space-y-1 text-sm text-red-100">
                    {importResult.result.errors.map((error, index) => (
                      <li key={`${error.row ?? "x"}-${index}`}>
                        {error.row != null ? `Riga ${error.row}` : "Riga"}: {error.message}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}
          </section>

          <section aria-labelledby="titolo-privacy" className="min-w-0 rounded-2xl border border-border bg-surface p-5 sm:p-6">
            <h2 id="titolo-privacy" className="text-lg font-semibold">
              Privacy e condivisione
            </h2>
            <p className="mt-1 text-sm text-muted">
              Tutto è privato per default. Le impostazioni si applicano al tuo profilo condiviso: «Amici accettati» richiede un&apos;amicizia accettata e non bloccata; «Utenti autenticati» rende la sezione visibile a chi ha un account su questa istanza. Note private e tag restano sempre privati.
            </p>
            {privacyNotice ? (
              <div role="status" className="mt-4 rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100">
                {privacyNotice}
              </div>
            ) : null}
            {privacyError ? (
              <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
                {privacyError}
              </div>
            ) : null}
            {privacyDrafts ? (
              <>
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                  {PRIVACY_VISIBILITY_FIELDS.map((field) => (
                    <div key={field.key}>
                      <label htmlFor={`privacy-${field.key}`} className={labelClass}>
                        {field.label}
                      </label>
                      <select
                        id={`privacy-${field.key}`}
                        value={privacyDrafts[field.key]}
                        onChange={(event) =>
                          setPrivacyDrafts((previous) =>
                            previous
                              ? {
                                  ...previous,
                                  [field.key]: event.target.value as VisibilityValue,
                                }
                              : previous,
                          )
                        }
                        className={inputClass}
                      >
                        {PRIVACY_VISIBILITY_OPTIONS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                      <p className="mt-1 text-xs text-muted">{field.hint}</p>
                    </div>
                  ))}
                </div>
                <div className="mt-4 space-y-3 rounded-xl border border-border bg-background/40 p-4">
                  <label className="flex items-start gap-3 text-sm">
                    <input
                      type="checkbox"
                      checked={privacyDrafts.profileSearchable}
                      onChange={(event) =>
                        setPrivacyDrafts((previous) =>
                          previous
                            ? { ...previous, profileSearchable: event.target.checked }
                            : previous,
                        )
                      }
                      className="mt-0.5 h-4 w-4 accent-[var(--accent)]"
                    />
                    <span>
                      <span className="block font-medium">Rendimi ricercabile</span>
                      <span className="block text-xs text-muted">
                        Consente agli altri utenti di trovarti per username o nome visualizzato nella ricerca profili (solo nome visualizzato e avatar).
                      </span>
                    </span>
                  </label>
                  <label className="flex items-start gap-3 text-sm">
                    <input
                      type="checkbox"
                      checked={privacyDrafts.aggregateContribution}
                      onChange={(event) =>
                        setPrivacyDrafts((previous) =>
                          previous
                            ? { ...previous, aggregateContribution: event.target.checked }
                            : previous,
                        )
                      }
                      className="mt-0.5 h-4 w-4 accent-[var(--accent)]"
                    />
                    <span>
                      <span className="block font-medium">Contribuisci alla media community</span>
                      <span className="block text-xs text-muted">
                        Consenso separato e disattivato di default: i tuoi voti contribuiranno solo agli aggregati con soglia minima quando la community interna sarà attiva (v0.5). I voti individuali restano privati.
                      </span>
                    </span>
                  </label>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <Button variant="secondary" onClick={() => void handleSavePrivacy()} disabled={privacySaving}>
                    {privacySaving ? "Salvataggio…" : "Salva privacy"}
                  </Button>
                  {privacy ? (
                    <p className="text-xs text-muted">
                      Ultimo aggiornamento: {new Date(privacy.updatedAt).toLocaleString("it-IT")}
                    </p>
                  ) : null}
                </div>
              </>
            ) : !privacyError ? (
              <p role="status" className="mt-4 text-sm text-muted">
                Caricamento delle impostazioni privacy…
              </p>
            ) : null}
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
