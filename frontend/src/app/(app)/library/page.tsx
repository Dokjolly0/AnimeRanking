"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, type components } from "@/lib/api/client";

type LibraryItem = components["schemas"]["LibraryItemOut"];
type AnimeStatus = components["schemas"]["Status"];

const STATUS_OPTIONS: Array<{ value: "" | AnimeStatus; label: string }> = [
  { value: "", label: "Tutti gli stati" },
  { value: "PLANNING", label: "Da guardare" },
  { value: "WATCHING", label: "In visione" },
  { value: "COMPLETED", label: "Completato" },
  { value: "PAUSED", label: "In pausa" },
  { value: "DROPPED", label: "Abbandonato" },
];

const STATUS_LABELS: Record<string, string> = Object.fromEntries(
  STATUS_OPTIONS.filter((option) => option.value).map((option) => [option.value, option.label]),
);
const STATUS_STYLES: Record<string, string> = {
  PLANNING: "border-accent/40 bg-accent/10 text-accent-strong",
  WATCHING: "border-sky-400/40 bg-sky-950/40 text-sky-100",
  COMPLETED: "border-emerald-400/40 bg-emerald-950/30 text-emerald-100",
  PAUSED: "border-amber-400/40 bg-amber-950/30 text-amber-100",
  DROPPED: "border-border bg-background/50 text-muted",
};
const PRIORITY_LABELS: Record<string, string> = {
  HIGH: "Priorità alta",
  NORMAL: "Priorità normale",
  LOW: "Priorità bassa",
};

const selectClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";

function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return "Non valutato";
  return value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

export default function LibraryPage() {
  const router = useRouter();
  const [statusFilter, setStatusFilter] = useState<"" | AnimeStatus>("");
  const [favoriteFilter, setFavoriteFilter] = useState<"" | "true" | "false">("");
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/library", {
        params: {
          query: {
            status: statusFilter || undefined,
            favorite: favoriteFilter === "" ? undefined : favoriteFilter === "true",
            limit: 20,
          },
        },
      })
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 200 && data) {
          setItems(data.items);
          setTotal(data.total);
          setNextCursor(data.nextCursor ?? null);
          setError(null);
        } else if (response.status === 401) {
          router.replace("/login");
        } else {
          setError("Impossibile caricare la tua libreria. Riprova.");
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
  }, [favoriteFilter, reloadKey, router, statusFilter]);

  function applyFilters(nextStatus: "" | AnimeStatus, nextFavorite: "" | "true" | "false") {
    if (nextStatus === statusFilter && nextFavorite === favoriteFilter) return;
    setLoading(true);
    setError(null);
    setItems([]);
    setNextCursor(null);
    setStatusFilter(nextStatus);
    setFavoriteFilter(nextFavorite);
  }

  async function loadMore() {
    if (!nextCursor) return;
    setLoadingMore(true);
    setError(null);
    try {
      const { data, response } = await api.GET("/api/v1/library", {
        params: {
          query: {
            status: statusFilter || undefined,
            favorite: favoriteFilter === "" ? undefined : favoriteFilter === "true",
            limit: 20,
            cursor: nextCursor,
          },
        },
      });
      if (response.status === 200 && data) {
        setItems((previous) => [...previous, ...data.items]);
        setTotal(data.total);
        setNextCursor(data.nextCursor ?? null);
      } else {
        setError("Impossibile caricare altri elementi. Riprova.");
      }
    } catch {
      setError("Impossibile contattare il server. Riprova.");
    } finally {
      setLoadingMore(false);
    }
  }

  const hasActiveFilters = statusFilter !== "" || favoriteFilter !== "";

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">Tracker personale</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Le mie liste</h1>
          <p className="mt-1.5 text-sm text-muted">
            {hasActiveFilters ? `${total} risultati con i filtri attivi` : `${total} titoli nella tua libreria`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/explore" className="inline-flex h-10 items-center rounded-lg border border-border bg-surface-strong px-4 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong">
            Aggiungi da Esplora
          </Link>
        </div>
      </header>

      <section aria-label="Filtri libreria" className="rounded-2xl border border-border bg-surface p-4 sm:p-5">
        <div className="grid gap-4 sm:grid-cols-2 lg:max-w-2xl">
          <div>
            <label htmlFor="filter-status" className="mb-1.5 block text-sm font-medium">
              Stato di visione
            </label>
            <select
              id="filter-status"
              value={statusFilter}
              onChange={(event) =>
                applyFilters(event.target.value as "" | AnimeStatus, favoriteFilter)
              }
              className={selectClass}
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option.value || "all"} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="filter-favorite" className="mb-1.5 block text-sm font-medium">
              Preferiti
            </label>
            <select
              id="filter-favorite"
              value={favoriteFilter}
              onChange={(event) =>
                applyFilters(statusFilter, event.target.value as "" | "true" | "false")
              }
              className={selectClass}
            >
              <option value="">Tutti</option>
              <option value="true">Solo preferiti</option>
              <option value="false">Solo non preferiti</option>
            </select>
          </div>
        </div>
        {hasActiveFilters ? (
          <div className="mt-4">
            <Button variant="ghost" size="sm" onClick={() => applyFilters("", "")}>
              Azzera filtri
            </Button>
          </div>
        ) : null}
      </section>

      {error ? (
        <div role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
          {error}
          <button
            type="button"
            className="ml-3 underline underline-offset-4"
            onClick={() => {
              setLoading(true);
              setError(null);
              setReloadKey((key) => key + 1);
            }}
          >
            Riprova
          </button>
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-3" aria-busy="true">
          {[0, 1, 2].map((item) => (
            <div key={item} className="h-32 animate-pulse rounded-2xl border border-border bg-surface" />
          ))}
          <p role="status" className="text-sm text-muted">
            Caricamento della libreria…
          </p>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface p-6">
          <p className="font-medium">
            {hasActiveFilters ? "Nessun titolo corrisponde ai filtri selezionati." : "La tua libreria è ancora vuota."}
          </p>
          <p className="mt-1 text-sm text-muted">
            {hasActiveFilters
              ? "Prova ad azzerare i filtri oppure cerca un nuovo titolo nel catalogo."
              : "Cerca un anime in Esplora e aprilo per aggiungerlo alla watchlist."}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {hasActiveFilters ? (
              <Button variant="secondary" size="sm" onClick={() => applyFilters("", "")}>
                Azzera filtri
              </Button>
            ) : null}
            <Link href="/explore" className="inline-flex h-10 items-center rounded-lg bg-accent px-4 text-sm font-medium text-accent-contrast hover:bg-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong">
              Vai a Esplora
            </Link>
          </div>
        </div>
      ) : (
        <>
          <ul className="space-y-3">
            {items.map((item) => {
              const totalEpisodes = item.anime.episodeCount;
              return (
                <li key={item.id}>
                  <article className="rounded-2xl border border-border bg-surface p-4 transition-colors hover:border-accent/50 sm:p-5">
                    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            href={`/anime/${item.animeId}`}
                            className="text-lg font-semibold leading-snug hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                          >
                            {item.anime.titleDisplay}
                          </Link>
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                              STATUS_STYLES[item.status] ?? "border-border text-muted"
                            }`}
                          >
                            {STATUS_LABELS[item.status] ?? item.status}
                          </span>
                          {item.favorite ? (
                            <span className="rounded-full border border-amber-400/40 bg-amber-950/30 px-2.5 py-0.5 text-xs font-medium text-amber-100">
                              ★ Preferito
                            </span>
                          ) : null}
                        </div>
                        {item.anime.titleOriginal ? (
                          <p className="mt-1 text-sm text-muted">{item.anime.titleOriginal}</p>
                        ) : null}
                        <p className="mt-2 text-xs text-muted">
                          {[
                            item.anime.format,
                            item.anime.startDate ? item.anime.startDate.slice(0, 4) : null,
                            item.anime.genres.map((genre) => genre.displayName).join(", ") || null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                        {item.privateNote ? (
                          <p className="mt-3 line-clamp-2 whitespace-pre-line rounded-lg border border-border bg-background/40 px-3 py-2 text-sm text-muted">
                            {item.privateNote}
                          </p>
                        ) : null}
                      </div>

                      <div className="flex shrink-0 flex-col gap-2 sm:w-64 sm:border-l sm:border-border sm:pl-4">
                        <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
                          <div>
                            <dt className="text-xs text-muted">Progresso</dt>
                            <dd className="font-semibold tabular-nums">
                              {item.progress}
                              <span className="font-normal text-muted">/{totalEpisodes ?? "?"}</span>
                            </dd>
                          </div>
                          <div>
                            <dt className="text-xs text-muted">Voto personale</dt>
                            <dd className="font-semibold tabular-nums">{formatScore(item.score)}</dd>
                          </div>
                          <div>
                            <dt className="text-xs text-muted">Priorità</dt>
                            <dd>{PRIORITY_LABELS[item.priority] ?? item.priority}</dd>
                          </div>
                          <div>
                            <dt className="text-xs text-muted">Date</dt>
                            <dd className="text-xs leading-5 text-muted">
                              {[item.startedOn, item.completedOn].filter(Boolean).join(" → ") || "—"}
                            </dd>
                          </div>
                        </dl>
                        <Link
                          href={`/anime/${item.animeId}`}
                          className="inline-flex h-9 items-center justify-center rounded-lg border border-border bg-surface-strong px-3 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                        >
                          Apri scheda
                        </Link>
                      </div>
                    </div>
                  </article>
                </li>
              );
            })}
          </ul>

          {nextCursor ? (
            <div className="flex justify-center">
              <Button variant="secondary" onClick={() => void loadMore()} disabled={loadingMore}>
                {loadingMore ? "Caricamento…" : "Carica altri titoli"}
              </Button>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
