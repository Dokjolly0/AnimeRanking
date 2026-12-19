"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, type components } from "@/lib/api/client";

type StatsResponse = components["schemas"]["StatsResponse"];

const MONTH_NAMES = [
  "gen",
  "feb",
  "mar",
  "apr",
  "mag",
  "giu",
  "lug",
  "ago",
  "set",
  "ott",
  "nov",
  "dic",
];

function monthLabel(value: string): string {
  const [year, month] = value.split("-");
  const index = Number(month) - 1;
  return `${MONTH_NAMES[index] ?? month} ${year}`;
}

function formatScore(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: digits });
}

function formatMinutes(minutes: number): string {
  if (minutes <= 0) return "0 min";
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return `${hours} h ${rest} min`;
}

function signed(value: number): string {
  const formatted = formatScore(Math.abs(value), 2);
  if (value > 0) return `+${formatted}`;
  if (value < 0) return `−${formatted}`;
  return formatted;
}

export default function StatsPage() {
  const router = useRouter();
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/stats/me")
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (response.status === 200 && data) {
          setStats(data);
          setError(null);
        } else {
          setError("Impossibile caricare le statistiche. Riprova.");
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
  }, [reloadKey, router]);

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-surface" />
        <div className="grid gap-3 sm:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((item) => (
            <div key={item} className="h-24 animate-pulse rounded-2xl border border-border bg-surface" />
          ))}
        </div>
        <p role="status" className="text-sm text-muted">
          Caricamento delle statistiche…
        </p>
      </div>
    );
  }

  if (error || !stats) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Statistiche non disponibili</h1>
        <p role="alert" className="mt-2 text-sm text-muted">
          {error ?? "Errore imprevisto."}
        </p>
        <Button
          className="mt-4"
          onClick={() => {
            setLoading(true);
            setError(null);
            setReloadKey((key) => key + 1);
          }}
        >
          Riprova
        </Button>
      </div>
    );
  }

  const maxDistribution = Math.max(1, ...stats.scoreDistribution.map((bucket) => bucket.count));
  const maxActivity = Math.max(
    1,
    ...stats.monthlyActivity.map((bucket) => Math.max(bucket.completions, bucket.statusChanges)),
  );
  const comparison = stats.communityComparison;
  const qualifiedGenres = stats.qualifiedGenrePreferences;

  return (
    <div className="space-y-6">
      <header>
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">Analisi</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Statistiche</h1>
        <p className="mt-1.5 text-sm text-muted">
          Tutti i valori sono calcolati dal backend sui soli tuoi dati. Fuso orario applicato:{" "}
          <span className="font-medium text-foreground">{stats.timezone}</span>.
        </p>
      </header>

      <section aria-label="Riepilogo statistiche" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-2xl border border-border bg-surface p-4">
          <p className="text-sm text-muted">Titoli in libreria</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">{stats.counts.total}</p>
          <p className="mt-1 text-xs text-muted">
            {stats.counts.completed} completati · {stats.counts.watching} in visione ·{" "}
            {stats.counts.planning} in watchlist
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-surface p-4">
          <p className="text-sm text-muted">Episodi visti</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">{stats.episodesWatched}</p>
          <p className="mt-1 text-xs text-muted">Somma del progresso corrente dei tuoi record.</p>
        </div>
        <div className="rounded-2xl border border-border bg-surface p-4">
          <p className="text-sm text-muted">Tempo visto stimato</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">
            {formatMinutes(stats.estimatedMinutes)}
          </p>
          <p className="mt-1 text-xs text-muted">
            Progresso × durata nota; stima, non misurazione. Titoli senza durata esclusi:{" "}
            {stats.entriesWithoutDuration}.
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-surface p-4">
          <p className="text-sm text-muted">Voto medio</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">
            {formatScore(stats.averageScore, 2)}
          </p>
          <p className="mt-1 text-xs text-muted">Media dei soli voti personali presenti.</p>
        </div>
        <div className="rounded-2xl border border-border bg-surface p-4">
          <p className="text-sm text-muted">Genere più visto (completati)</p>
          <p className="mt-1 text-2xl font-semibold">
            {stats.mostWatchedGenre ? stats.mostWatchedGenre.genre.displayName : "—"}
          </p>
          <p className="mt-1 text-xs text-muted">
            {stats.mostWatchedGenre
              ? `${stats.mostWatchedGenre.completedCount} titoli completati in questo genere.`
              : "Nessun titolo completato con generi."}
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-surface p-4">
          <p className="text-sm text-muted">Tempo medio di completamento</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">
            {stats.averageCompletionDays === null
              ? "—"
              : `${formatScore(stats.averageCompletionDays, 2)} gg`}
          </p>
          <p className="mt-1 text-xs text-muted">
            Tra date note di inizio e fine; campioni: {stats.completionSamples}.
          </p>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section
          aria-labelledby="titolo-distribuzione-voti"
          className="min-w-0 rounded-2xl border border-border bg-surface p-5"
        >
          <h2 id="titolo-distribuzione-voti" className="text-lg font-semibold">
            Distribuzione dei voti
          </h2>
          {stats.scoreDistribution.length === 0 ? (
            <p className="mt-3 text-sm text-muted">Nessun voto personale registrato.</p>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {stats.scoreDistribution.map((bucket) => (
                <li key={bucket.score} className="flex items-center gap-3 text-sm">
                  <span className="w-12 shrink-0 text-right font-medium tabular-nums">
                    {formatScore(bucket.score, 1)}
                  </span>
                  <div className="h-3 min-w-0 flex-1 overflow-hidden rounded-full bg-background" aria-hidden="true">
                    <div
                      className="h-full rounded-full bg-accent"
                      style={{ width: `${Math.max(4, (bucket.count / maxDistribution) * 100)}%` }}
                    />
                  </div>
                  <span className="w-8 shrink-0 text-right tabular-nums text-muted">
                    {bucket.count}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section
          aria-labelledby="titolo-generi-preferiti"
          className="min-w-0 rounded-2xl border border-border bg-surface p-5"
        >
          <h2 id="titolo-generi-preferiti" className="text-lg font-semibold">
            Generi preferiti
          </h2>
          <p className="mt-1 text-xs text-muted">
            Media e conteggio dei tuoi anime valutati per genere; mostrati solo i generi con almeno 3 titoli valutati. Un titolo multigenere contribuisce a ciascun genere.
          </p>
          {qualifiedGenres.length === 0 ? (
            <p className="mt-3 text-sm text-muted">
              Nessun genere raggiunge ancora 3 titoli valutati.
            </p>
          ) : (
            <ul className="mt-4 space-y-2">
              {qualifiedGenres.map((row) => (
                <li
                  key={row.genre.slug}
                  className="flex items-center justify-between gap-3 rounded-xl border border-border bg-background/40 px-3 py-2 text-sm"
                >
                  <span className="font-medium">{row.genre.displayName}</span>
                  <span className="text-muted">
                    Media {formatScore(row.averageScore, 2)} · {row.ratedCount} valutati
                  </span>
                </li>
              ))}
            </ul>
          )}
          <details className="mt-4">
            <summary className="cursor-pointer text-sm text-muted hover:text-foreground">
              Tutti i generi con almeno un titolo valutato ({stats.genrePreferences.length})
            </summary>
            <ul className="mt-2 space-y-1 text-sm text-muted">
              {stats.genrePreferences.map((row) => (
                <li key={row.genre.slug}>
                  {row.genre.displayName}: media {formatScore(row.averageScore, 2)} ({row.ratedCount})
                </li>
              ))}
            </ul>
          </details>
        </section>
      </div>

      <section
        aria-labelledby="titolo-attivita-mensile"
        className="min-w-0 rounded-2xl border border-border bg-surface p-5"
      >
        <h2 id="titolo-attivita-mensile" className="text-lg font-semibold">
          Attività mensile
        </h2>
        <p className="mt-1 text-xs text-muted">
          Ultimi 12 mesi nel tuo fuso orario ({stats.timezone}). Completamenti e cambi di stato derivano dagli eventi realmente registrati.
        </p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[420px] border-collapse text-left text-sm">
            <caption className="sr-only">
              Completamenti e cambi di stato per mese, ultimi 12 mesi
            </caption>
            <thead>
              <tr className="border-b border-border text-xs uppercase tracking-wide text-muted">
                <th scope="col" className="py-2 pr-3 font-medium">Mese</th>
                <th scope="col" className="py-2 pr-3 font-medium">Completamenti</th>
                <th scope="col" className="py-2 pr-3 font-medium">Cambi di stato</th>
                <th scope="col" className="py-2 font-medium">Andamento</th>
              </tr>
            </thead>
            <tbody>
              {stats.monthlyActivity.map((bucket) => (
                <tr key={bucket.month} className="border-b border-border/60 last:border-0">
                  <th scope="row" className="py-2 pr-3 font-medium capitalize">
                    {monthLabel(bucket.month)}
                  </th>
                  <td className="py-2 pr-3 tabular-nums">{bucket.completions}</td>
                  <td className="py-2 pr-3 tabular-nums">{bucket.statusChanges}</td>
                  <td className="py-2">
                    <div className="flex items-center gap-1" aria-hidden="true">
                      <span
                        className="block h-2 rounded-full bg-success"
                        style={{
                          width: `${Math.max(
                            bucket.completions > 0 ? 4 : 0,
                            (bucket.completions / maxActivity) * 70,
                          )}px`,
                        }}
                      />
                      <span
                        className="block h-2 rounded-full bg-accent"
                        style={{
                          width: `${Math.max(
                            bucket.statusChanges > 0 ? 4 : 0,
                            (bucket.statusChanges / maxActivity) * 70,
                          )}px`,
                        }}
                      />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-muted">
          <span className="inline-block h-2 w-3 rounded-full bg-success align-middle" aria-hidden="true" /> Completamenti ·{" "}
          <span className="inline-block h-2 w-3 rounded-full bg-accent align-middle" aria-hidden="true" /> Cambi di stato
        </p>
      </section>

      <section
        aria-labelledby="titolo-confronto-community"
        className="min-w-0 rounded-2xl border border-border bg-surface p-5"
      >
        <h2 id="titolo-confronto-community" className="text-lg font-semibold">
          Sopra o sotto la community esterna
        </h2>
        <p className="mt-1 text-xs text-muted">
          Differenza = voto personale − voto esterno, per i titoli con entrambe le valutazioni disponibili. Positiva = più apprezzato rispetto alla community; non è una misura scientifica di qualità.
        </p>
        {comparison.comparedCount === 0 ? (
          <p className="mt-3 text-sm text-muted">
            Nessun titolo valutato ha anche un voto esterno disponibile nel catalogo locale.
          </p>
        ) : (
          <>
            <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-border bg-background/40 p-3">
                <dt className="text-xs text-muted">Confrontati</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums">{comparison.comparedCount}</dd>
              </div>
              <div className="rounded-xl border border-border bg-background/40 p-3">
                <dt className="text-xs text-muted">Sopra community</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums text-success">{comparison.aboveCount}</dd>
              </div>
              <div className="rounded-xl border border-border bg-background/40 p-3">
                <dt className="text-xs text-muted">Sotto community</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums">{comparison.belowCount}</dd>
              </div>
              <div className="rounded-xl border border-border bg-background/40 p-3">
                <dt className="text-xs text-muted">Differenza media</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums">
                  {comparison.averageDifference == null ? "—" : signed(comparison.averageDifference)}
                </dd>
              </div>
            </dl>
            <p className="mt-2 text-xs text-muted">Pari: {comparison.equalCount}</p>
            <ul className="mt-4 space-y-2">
              {comparison.items.map((item) => (
                <li
                  key={item.animeId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 px-3 py-2 text-sm"
                >
                  <a
                    href={`/anime/${item.animeId}`}
                    className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    {item.title}
                  </a>
                  <span className="text-muted">
                    Tuo {formatScore(item.personalScore, 1)} · Esterno{" "}
                    {formatScore(item.externalScore, 1)}
                    {item.externalProvider ? ` (${item.externalProvider})` : ""} ·{" "}
                    <span className="font-medium text-foreground">{signed(item.difference)}</span>
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}
