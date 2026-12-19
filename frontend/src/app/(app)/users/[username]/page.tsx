"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type ProfileOut = components["schemas"]["ProfileOut"];
type CompareOut = components["schemas"]["CompareOut"];

const STATUS_LABELS: Record<string, string> = {
  PLANNING: "Da guardare",
  WATCHING: "In visione",
  COMPLETED: "Completato",
  PAUSED: "In pausa",
  DROPPED: "Abbandonato",
};

const PRIORITY_LABELS: Record<string, string> = {
  LOW: "Bassa",
  NORMAL: "Normale",
  HIGH: "Alta",
};

function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString("it-IT");
}

function formatMinutes(minutes: number): string {
  if (minutes <= 0) return "0 min";
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return hours === 0 ? `${rest} min` : `${hours} h ${rest} min`;
}

function extractError(error: unknown, fallback: string): string {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return fallback;
}

export default function UserProfilePage() {
  const params = useParams<{ username: string }>();
  const router = useRouter();
  const username = decodeURIComponent(params.username ?? "");
  const [profile, setProfile] = useState<ProfileOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [notAvailable, setNotAvailable] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [sending, setSending] = useState(false);
  const [compare, setCompare] = useState<CompareOut | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [reportDrafts, setReportDrafts] = useState<Record<number, string>>({});
  const [reportBusyId, setReportBusyId] = useState<number | null>(null);
  const [reportNotice, setReportNotice] = useState<string | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);

  useEffect(() => {
    if (!username) return;
    let active = true;
    api
      .GET("/api/v1/users/{username}", { params: { path: { username } } })
      .then(({ data, response, error: apiError }) => {
        if (!active) return;
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (response.status === 404) {
          setNotAvailable(true);
          setLoading(false);
          return;
        }
        if (response.status === 200 && data) {
          setProfile(data);
          setError(null);
          setNotAvailable(false);
        } else {
          setError(extractError(apiError, "Impossibile caricare il profilo. Riprova."));
        }
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setError("Impossibile contattare il server. Riprova.");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reloadKey, router, username]);

  async function handleCompare() {
    if (!profile) return;
    setCompareLoading(true);
    setCompareError(null);
    try {
      const { data, response, error: apiError } = await api.GET(
        "/api/v1/users/{username}/compare",
        { params: { path: { username: profile.username } } },
      );
      if (response.status === 200 && data) {
        setCompare(data);
      } else if (response.status === 404) {
        setCompare(null);
        setCompareError("Confronto non disponibile con le attuali impostazioni di privacy.");
      } else {
        setCompareError(extractError(apiError, "Impossibile calcolare il confronto. Riprova."));
      }
    } catch {
      setCompareError("Impossibile contattare il server. Riprova.");
    } finally {
      setCompareLoading(false);
    }
  }

  async function submitReport(reviewId: number) {
    const reason = (reportDrafts[reviewId] ?? "").trim();
    setReportNotice(null);
    setReportError(null);
    if (!reason) {
      setReportError("Inserisci il motivo della segnalazione.");
      return;
    }
    setReportBusyId(reviewId);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.POST("/api/v1/reports", {
        body: { targetType: "REVIEW", targetId: reviewId, reason },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201) {
        setReportDrafts((previous) => ({ ...previous, [reviewId]: "" }));
        setReportNotice("Segnalazione inviata. Il contenuto verrà valutato dalla moderazione.");
      } else if (response.status === 401) {
        router.replace("/login");
      } else if (response.status === 404) {
        setReportError("Contenuto non disponibile o non più visibile.");
      } else {
        setReportError(extractError(apiError, "Impossibile inviare la segnalazione."));
      }
    } catch {
      setReportError("Impossibile contattare il server. Riprova.");
    } finally {
      setReportBusyId(null);
    }
  }

  async function handleFriendRequest() {
    if (!profile) return;
    setSending(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.POST("/api/v1/friends/requests", {
        body: { username: profile.username },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201) {
        setProfile({ ...profile, relation: "OUTGOING_REQUEST" });
        setNotice(`Richiesta di amicizia inviata a @${profile.username}.`);
        return;
      }
      setActionError(extractError(apiError, "Impossibile inviare la richiesta di amicizia."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-surface" />
        <div className="h-32 animate-pulse rounded-2xl border border-border bg-surface" />
        <div className="h-48 animate-pulse rounded-2xl border border-border bg-surface" />
        <p role="status" className="text-sm text-muted">
          Caricamento del profilo…
        </p>
      </div>
    );
  }

  if (notAvailable || !profile) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-xl font-semibold">Profilo non disponibile</h1>
        <p className="mt-2 text-sm text-muted">
          {notAvailable
            ? "Il profilo non esiste oppure non è visibile con le attuali impostazioni di privacy."
            : error ?? "Errore imprevisto."}
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          {!notAvailable ? (
            <Button
              onClick={() => {
                setLoading(true);
                setError(null);
                setReloadKey((key) => key + 1);
              }}
            >
              Riprova
            </Button>
          ) : null}
          <Link
            href="/community"
            className="inline-flex h-10 items-center rounded-lg border border-border bg-surface-strong px-4 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
          >
            Torna alla Community
          </Link>
        </div>
      </div>
    );
  }

  const hasAnySharedSection =
    profile.ratings != null ||
    profile.lists != null ||
    profile.watchlist != null ||
    profile.stats != null ||
    profile.reviews != null ||
    profile.collections != null;
  const stats = profile.stats ?? null;
  const maxDistribution = stats
    ? Math.max(1, ...stats.scoreDistribution.map((bucket) => bucket.count))
    : 1;

  return (
    <div className="space-y-6">
      <Link
        href="/community"
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
      >
        ← Torna alla Community
      </Link>

      {actionError ? (
        <div role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
          {actionError}
        </div>
      ) : null}
      {notice ? (
        <div role="status" className="rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100">
          {notice}
        </div>
      ) : null}

      <header className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-center gap-4">
            <span
              aria-hidden="true"
              className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-border bg-surface-strong text-lg font-semibold text-accent-strong"
            >
              {profile.avatarUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={profile.avatarUrl} alt="" className="h-full w-full object-cover" />
              ) : (
                (profile.displayName || profile.username).slice(0, 2).toUpperCase()
              )}
            </span>
            <div className="min-w-0">
              <h1 className="text-balance text-2xl font-semibold tracking-tight">
                {profile.displayName}
              </h1>
              <p className="text-sm text-muted">@{profile.username}</p>
              <p className="mt-1 text-xs text-muted">
                {profile.isSelf
                  ? "Questo è il tuo profilo pubblico"
                  : profile.relation === "FRIENDS"
                    ? "Siete amici"
                    : profile.relation === "OUTGOING_REQUEST"
                      ? "Richiesta di amicizia inviata"
                      : profile.relation === "INCOMING_REQUEST"
                        ? "Richiesta di amicizia ricevuta"
                        : "Non siete amici"}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {profile.isSelf ? (
              <Link
                href="/settings"
                className="inline-flex h-10 items-center rounded-lg border border-border bg-surface-strong px-4 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
              >
                Gestisci privacy
              </Link>
            ) : null}
            {!profile.isSelf ? (
              <Button
                variant="secondary"
                onClick={() => void handleCompare()}
                disabled={compareLoading}
              >
                {compareLoading ? "Confronto…" : "Confronta i vostri voti"}
              </Button>
            ) : null}
            {!profile.isSelf && profile.relation === "NONE" ? (
              <Button onClick={() => void handleFriendRequest()} disabled={sending}>
                {sending ? "Invio…" : "Chiedi amicizia"}
              </Button>
            ) : null}
            {profile.relation === "INCOMING_REQUEST" ? (
              <Link
                href="/community"
                className="inline-flex h-10 items-center rounded-lg border border-border bg-surface-strong px-4 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
              >
                Rispondi dalla Community
              </Link>
            ) : null}
          </div>
        </div>
      </header>

      {compareError ? (
        <div role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
          {compareError}
        </div>
      ) : null}

      {compare ? (
        <section aria-labelledby="titolo-confronto-voti" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-confronto-voti" className="text-lg font-semibold">
            Confronto con @{compare.username}
          </h2>
          <p className="mt-1 text-xs text-muted">
            Titoli valutati da entrambi con voti visibili. Differenza = tuo voto − voto di {compare.displayName}.
          </p>
          <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Titoli in comune</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">{compare.commonCount}</dd>
            </div>
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Differenza media</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">
                {formatScore(compare.averageDifference)}
              </dd>
            </div>
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Affinità indicativa</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">
                {compare.affinity === null ? "—" : `${formatScore(compare.affinity)}/100`}
              </dd>
            </div>
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Soglia affinità</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">
                {compare.affinityMinCommon} titoli
              </dd>
            </div>
          </dl>
          <p className="mt-2 text-xs text-muted">
            L&apos;affinità è solo un indicatore illustrativo (100 × (1 − errore medio assoluto / 9)) mostrato con almeno {compare.affinityMinCommon} titoli in comune; non è una previsione psicologica né una garanzia di gusti simili.
          </p>
          {compare.items.length === 0 ? (
            <p className="mt-3 text-sm text-muted">Nessun titolo valutato da entrambi.</p>
          ) : (
            <ul className="mt-4 space-y-2">
              {compare.items.map((item) => (
                <li
                  key={item.animeId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 px-3 py-2 text-sm"
                >
                  <Link
                    href={`/anime/${item.animeId}`}
                    className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    {item.title}
                  </Link>
                  <span className="text-muted">
                    Tuo {formatScore(item.myScore)} · {compare.displayName}{" "}
                    {formatScore(item.theirScore)} ·{" "}
                    <span className="font-medium text-foreground">
                      {item.difference > 0 ? "+" : item.difference < 0 ? "−" : ""}
                      {formatScore(Math.abs(item.difference))}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {reportError ? (
        <div role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
          {reportError}
        </div>
      ) : null}
      {reportNotice ? (
        <div role="status" className="rounded-lg border border-emerald-400/40 bg-emerald-950/30 px-3 py-2 text-sm text-emerald-100">
          {reportNotice}
        </div>
      ) : null}

      {!hasAnySharedSection ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface p-6">
          <p className="font-medium">Nessuna sezione condivisa con te.</p>
          <p className="mt-1 text-sm text-muted">
            Questo profilo non rende visibili voti, liste, statistiche, recensioni o collezioni con le tue attuali autorizzazioni. Le sezioni non autorizzate non vengono inviate.
          </p>
        </div>
      ) : null}

      {profile.ratings != null ? (
        <section aria-labelledby="titolo-profilo-voti" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-profilo-voti" className="text-lg font-semibold">
            Voti ({profile.ratings.length})
          </h2>
          {profile.ratings.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nessun voto pubblico.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {profile.ratings.map((item) => (
                <li
                  key={item.animeId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 px-3 py-2 text-sm"
                >
                  <span className="min-w-0">
                    <Link
                      href={`/anime/${item.animeId}`}
                      className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      {item.title}
                    </Link>
                    {item.titleOriginal ? (
                      <span className="ml-2 text-xs text-muted">{item.titleOriginal}</span>
                    ) : null}
                  </span>
                  <span className="font-semibold tabular-nums text-accent-strong">
                    {formatScore(item.score)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {profile.lists != null ? (
        <section aria-labelledby="titolo-profilo-liste" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-profilo-liste" className="text-lg font-semibold">
            Liste e stati ({profile.lists.length})
          </h2>
          {profile.lists.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nessun titolo condiviso in lista.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {profile.lists.map((item) => (
                <li
                  key={item.animeId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 px-3 py-2 text-sm"
                >
                  <span>
                    <Link
                      href={`/anime/${item.animeId}`}
                      className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      {item.title}
                    </Link>
                  </span>
                  <span className="text-xs text-muted">
                    {STATUS_LABELS[item.status] ?? item.status} · {item.progress}/{item.episodeCount ?? "?"}
                    {item.startedOn ? ` · inizio ${item.startedOn}` : ""}
                    {item.completedOn ? ` · fine ${item.completedOn}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {profile.watchlist != null ? (
        <section aria-labelledby="titolo-profilo-watchlist" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-profilo-watchlist" className="text-lg font-semibold">
            Watchlist ({profile.watchlist.length})
          </h2>
          {profile.watchlist.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Watchlist vuota o non condivisa.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {profile.watchlist.map((item) => (
                <li
                  key={item.animeId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 px-3 py-2 text-sm"
                >
                  <Link
                    href={`/anime/${item.animeId}`}
                    className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    {item.title}
                  </Link>
                  <span className="text-xs text-muted">
                    Priorità {PRIORITY_LABELS[item.priority] ?? item.priority}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {stats ? (
        <section aria-labelledby="titolo-profilo-statistiche" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-profilo-statistiche" className="text-lg font-semibold">
            Statistiche condivise
          </h2>
          <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Titoli in libreria</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">{stats.counts.total}</dd>
            </div>
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Episodi visti</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">{stats.episodesWatched}</dd>
            </div>
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Tempo stimato</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">
                {formatMinutes(stats.estimatedMinutes)}
              </dd>
            </div>
            <div className="rounded-xl border border-border bg-background/40 p-3">
              <dt className="text-xs text-muted">Voto medio</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">
                {formatScore(stats.averageScore)}
              </dd>
            </div>
          </dl>
          {stats.scoreDistribution.length > 0 ? (
            <div className="mt-5">
              <h3 className="text-sm font-semibold">Distribuzione dei voti</h3>
              <ul className="mt-2 space-y-1.5 text-sm">
                {stats.scoreDistribution.map((bucket) => (
                  <li key={bucket.score} className="flex items-center gap-2">
                    <span className="w-10 text-right tabular-nums">{formatScore(bucket.score)}</span>
                    <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-background" aria-hidden="true">
                      <div
                        className="h-full rounded-full bg-accent"
                        style={{ width: `${Math.max(4, (bucket.count / maxDistribution) * 100)}%` }}
                      />
                    </div>
                    <span className="w-6 text-right text-xs tabular-nums text-muted">{bucket.count}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {stats.qualifiedGenrePreferences.length > 0 ? (
            <div className="mt-5">
              <h3 className="text-sm font-semibold">Generi preferiti (almeno 3 valutati)</h3>
              <ul className="mt-2 flex flex-wrap gap-2 text-sm">
                {stats.qualifiedGenrePreferences.map((row) => (
                  <li key={row.genre.slug} className="rounded-full border border-border bg-background/40 px-3 py-1">
                    {row.genre.displayName}: {formatScore(row.averageScore)} ({row.ratedCount})
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="mt-4 text-xs text-muted">
            {stats.mostWatchedGenre
              ? `Genere più visto: ${stats.mostWatchedGenre.genre.displayName} (${stats.mostWatchedGenre.completedCount} completati). `
              : ""}
            {stats.communityComparison.comparedCount > 0
              ? `Confronto community: ${stats.communityComparison.aboveCount} sopra, ${stats.communityComparison.belowCount} sotto, differenza media ${formatScore(stats.communityComparison.averageDifference)}.`
              : "Nessun confronto con voti esterni disponibile."}
            {stats.averageCompletionDays !== null
              ? ` Tempo medio di completamento: ${formatScore(stats.averageCompletionDays)} giorni (${stats.completionSamples} campioni).`
              : ""}
          </p>
          <p className="mt-1 text-xs text-muted">
            Dati aggregati; titoli senza durata esclusi dal tempo stimato ({stats.entriesWithoutDuration}).
          </p>
        </section>
      ) : null}

      {profile.reviews != null ? (
        <section aria-labelledby="titolo-profilo-recensioni" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-profilo-recensioni" className="text-lg font-semibold">
            Recensioni ({profile.reviews.length})
          </h2>
          {profile.reviews.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nessuna recensione condivisa.</p>
          ) : (
            <ul className="mt-3 space-y-3">
              {profile.reviews.map((review) => (
                <li
                  key={`${review.animeId}-${review.updatedAt}`}
                  className="rounded-xl border border-border bg-background/40 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Link
                      href={`/anime/${review.animeId}`}
                      className="font-semibold hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      {review.title}
                    </Link>
                    <span className="text-xs text-muted">
                      {review.spoiler ? "Contiene spoiler · " : ""}
                      Aggiornata {formatDate(review.updatedAt)}
                    </span>
                  </div>
                  {review.spoiler ? (
                    <details className="mt-2">
                      <summary className="cursor-pointer text-sm text-muted hover:text-foreground">
                        Mostra recensione (contiene spoiler)
                      </summary>
                      <p className="mt-2 whitespace-pre-line text-sm leading-6 text-foreground/90">
                        {review.body}
                      </p>
                    </details>
                  ) : (
                    <p className="mt-2 whitespace-pre-line text-sm leading-6 text-foreground/90">
                      {review.body}
                    </p>
                  )}
                  {!profile.isSelf ? (
                    <details className="mt-3">
                      <summary className="cursor-pointer text-xs text-muted hover:text-foreground">
                        Segnala recensione
                      </summary>
                      <div className="mt-2 space-y-2">
                        <label
                          htmlFor={`report-reason-${review.id}`}
                          className="block text-xs font-medium text-muted"
                        >
                          Motivo della segnalazione
                        </label>
                        <textarea
                          id={`report-reason-${review.id}`}
                          rows={2}
                          maxLength={1000}
                          value={reportDrafts[review.id] ?? ""}
                          onChange={(event) =>
                            setReportDrafts((previous) => ({
                              ...previous,
                              [review.id]: event.target.value,
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                          placeholder="Spiega brevemente il problema…"
                        />
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => void submitReport(review.id)}
                          disabled={reportBusyId !== null}
                        >
                          {reportBusyId === review.id ? "Invio…" : "Invia segnalazione"}
                        </Button>
                      </div>
                    </details>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {profile.collections != null ? (
        <section aria-labelledby="titolo-profilo-collezioni" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-profilo-collezioni" className="text-lg font-semibold">
            Collezioni condivise ({profile.collections.length})
          </h2>
          {profile.collections.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nessuna collezione condivisa.</p>
          ) : (
            <ul className="mt-3 space-y-3">
              {profile.collections.map((collection) => (
                <li key={collection.id} className="rounded-xl border border-border bg-background/40 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-semibold">{collection.name}</h3>
                    <span className="text-xs text-muted">
                      {collection.kind === "MANUAL" ? "Ranking manuale" : "Filtro dinamico"}
                    </span>
                  </div>
                  {collection.description ? (
                    <p className="mt-1 text-sm text-muted">{collection.description}</p>
                  ) : null}
                  {collection.scope ? (
                    <p className="mt-1 text-xs text-muted">
                      Ambito: <code className="rounded bg-background/60 px-1.5 py-0.5">{collection.scope}</code>
                    </p>
                  ) : null}
                  {collection.items.length === 0 ? (
                    <p className="mt-2 text-sm text-muted">Nessun elemento visibile.</p>
                  ) : (
                    <ol className="mt-2 space-y-1.5">
                      {collection.items.map((item) => (
                        <li
                          key={`${collection.id}-${item.rank}`}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-1.5 text-sm"
                        >
                          <span className="min-w-0">
                            <span className="mr-2 text-xs tabular-nums text-muted">#{item.rank}</span>
                            <Link
                              href={`/anime/${item.animeId}`}
                              className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                            >
                              {item.title}
                            </Link>
                          </span>
                          <span className="text-xs text-muted">
                            {item.difference !== null
                              ? `Differenza ${formatScore(item.difference)}`
                              : item.personalScore !== null
                                ? `Voto ${formatScore(item.personalScore)}`
                                : item.externalScore !== null
                                  ? `Esterno ${formatScore(item.externalScore)}`
                                  : ""}
                          </span>
                        </li>
                      ))}
                    </ol>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
    </div>
  );
}
