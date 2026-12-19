"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";
import { cn } from "@/lib/utils";

type Dashboard = components["schemas"]["DashboardResponse"];
type LibraryItem = components["schemas"]["LibraryItemOut"];

const statusLabels: Record<string, string> = {
  PLANNING: "Da guardare",
  WATCHING: "In visione",
  COMPLETED: "Completato",
  PAUSED: "In pausa",
  DROPPED: "Abbandonato",
};

const priorityLabels: Record<string, string> = {
  HIGH: "Priorità alta",
  NORMAL: "Priorità normale",
  LOW: "Priorità bassa",
};

function formatScore(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

export default function DashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAnimeId, setBusyAnimeId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/dashboard")
      .then(({ data: payload, response }) => {
        if (!active) return;
        if (response.status === 200 && payload) {
          setData(payload);
          setError(null);
        } else if (response.status === 401) {
          router.replace("/login");
        } else {
          setError("Impossibile caricare la dashboard. Riprova.");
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
  }, [refreshKey, router]);

  async function handleIncrement(animeId: number) {
    setBusyAnimeId(animeId);
    setActionError(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response } = await api.POST("/api/v1/library/{anime_id}/progress", {
        params: { path: { anime_id: animeId } },
        headers: {
          "X-CSRFToken": csrfToken,
          "Idempotency-Key": crypto.randomUUID(),
        },
      });
      if (response.status === 200) {
        setRefreshKey((key) => key + 1);
        return;
      }
      if (response.status === 409) {
        setActionError("Totale episodi raggiunto o richiesta duplicata: aggiorna la pagina.");
      } else {
        setActionError("Impossibile aggiornare il progresso. Riprova.");
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusyAnimeId(null);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-48 animate-pulse rounded-lg bg-surface" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((item) => (
            <div key={item} className="h-24 animate-pulse rounded-2xl border border-border bg-surface" />
          ))}
        </div>
        <p role="status" className="text-sm text-muted">
          Caricamento della dashboard…
        </p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Dashboard non disponibile</h1>
        <p role="alert" className="mt-2 text-sm text-muted">
          {error || "Errore imprevisto."}
        </p>
        <Button
          className="mt-4"
          onClick={() => {
            setLoading(true);
            setError(null);
            setRefreshKey((key) => key + 1);
          }}
        >
          Riprova
        </Button>
      </div>
    );
  }

  const stats = [
    { label: "In visione", value: data.counts.watching },
    { label: "Completati", value: data.counts.completed },
    { label: "Da guardare", value: data.counts.planning },
    { label: "Voto medio", value: formatScore(data.averageScore) },
  ];

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">Panoramica</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Dashboard</h1>
          <p className="mt-1.5 text-sm text-muted">
            Il riepilogo del tuo tracker: {data.counts.total} titoli in libreria, {data.counts.favorites} preferiti.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/explore" className={cn(buttonVariants({ size: "sm" }))}>
            Esplora il catalogo
          </Link>
          <Link href="/settings" className={cn(buttonVariants({ variant: "secondary", size: "sm" }))}>
            Esporta dati
          </Link>
        </div>
      </header>

      {actionError ? (
        <div role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
          {actionError}
        </div>
      ) : null}

      <section aria-label="Riepilogo" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => (
          <div key={stat.label} className="rounded-2xl border border-border bg-surface p-5">
            <p className="text-sm text-muted">{stat.label}</p>
            <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight">{stat.value}</p>
          </div>
        ))}
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <section aria-labelledby="titolo-in-visione" className="rounded-2xl border border-border bg-surface p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 id="titolo-in-visione" className="text-lg font-semibold">
              In visione
            </h2>
            <Link href="/library" className="text-sm text-accent-strong underline-offset-4 hover:underline">
              Tutte le liste
            </Link>
          </div>
          {data.watching.length === 0 ? (
            <p className="mt-4 rounded-xl border border-dashed border-border p-4 text-sm text-muted">
              Nessun anime in visione. Aggiungine uno da Esplora o dalla tua libreria.
            </p>
          ) : (
            <ul className="mt-4 space-y-3">
              {data.watching.map((item) => (
                <WatchingRow
                  key={item.id}
                  item={item}
                  busy={busyAnimeId === item.animeId}
                  onIncrement={() => void handleIncrement(item.animeId)}
                />
              ))}
            </ul>
          )}
        </section>

        <section aria-labelledby="titolo-watchlist" className="rounded-2xl border border-border bg-surface p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 id="titolo-watchlist" className="text-lg font-semibold">
              Prossimi dalla watchlist
            </h2>
            <Link href="/library" className="text-sm text-accent-strong underline-offset-4 hover:underline">
              Gestisci
            </Link>
          </div>
          {data.watchlistNext.length === 0 ? (
            <p className="mt-4 rounded-xl border border-dashed border-border p-4 text-sm text-muted">
              La watchlist è vuota.
            </p>
          ) : (
            <ul className="mt-4 space-y-2">
              {data.watchlistNext.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 rounded-xl border border-border bg-background/40 px-3 py-2.5">
                  <Link
                    href={`/anime/${item.animeId}`}
                    className="min-w-0 truncate text-sm font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    {item.anime.titleDisplay}
                  </Link>
                  <span className="shrink-0 rounded-full border border-border px-2 py-0.5 text-xs text-muted">
                    {priorityLabels[item.priority] || item.priority}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section aria-labelledby="titolo-genere" className="rounded-2xl border border-border bg-surface p-5">
        <h2 id="titolo-genere" className="text-lg font-semibold">
          Il tuo genere preferito
        </h2>
        {data.topByFavoriteGenre ? (
          <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
            <div className="rounded-xl border border-border bg-background/40 p-4">
              <p className="text-sm text-muted">Genere con la media più alta</p>
              <p className="mt-1 text-2xl font-semibold text-accent-strong">
                {data.topByFavoriteGenre.genre.displayName}
              </p>
              <p className="mt-1 text-sm text-muted">
                Media {formatScore(data.topByFavoriteGenre.averageScore)} su {data.topByFavoriteGenre.ratedCount} titoli valutati
              </p>
            </div>
            <ol className="space-y-2">
              {data.topByFavoriteGenre.items.map((item) => (
                <li key={item.animeId} className="flex items-center gap-3 rounded-xl border border-border px-3 py-2">
                  <span className="w-6 text-center text-sm font-semibold tabular-nums text-accent-strong">
                    {item.rank}
                  </span>
                  <Link
                    href={`/anime/${item.animeId}`}
                    className="min-w-0 flex-1 truncate text-sm font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    {item.title}
                  </Link>
                  <span className="text-sm font-semibold tabular-nums">{formatScore(item.score)}</span>
                </li>
              ))}
            </ol>
          </div>
        ) : (
          <p className="mt-4 rounded-xl border border-dashed border-border p-4 text-sm text-muted">
            Valuta almeno 3 titoli dello stesso genere per vedere il tuo genere preferito.
          </p>
        )}
      </section>
    </div>
  );
}

function WatchingRow({
  item,
  busy,
  onIncrement,
}: {
  item: LibraryItem;
  busy: boolean;
  onIncrement: () => void;
}) {
  const total = item.anime.episodeCount;
  return (
    <li className="flex flex-col gap-3 rounded-xl border border-border bg-background/40 p-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <Link
          href={`/anime/${item.animeId}`}
          className="block truncate text-sm font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
        >
          {item.anime.titleDisplay}
        </Link>
        <p className="mt-0.5 text-xs text-muted">
          {item.anime.format} · {statusLabels[item.status] || item.status}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-3">
        <span className="text-sm font-semibold tabular-nums">
          {item.progress}
          <span className="font-normal text-muted">/{total ?? "?"}</span>
        </span>
        <Button size="sm" variant="secondary" onClick={onIncrement} disabled={busy}>
          {busy ? "…" : "+1 episodio"}
        </Button>
      </div>
    </li>
  );
}
