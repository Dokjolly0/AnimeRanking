"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type CollectionOut = components["schemas"]["CollectionOut"];
type CollectionResultsResponse = components["schemas"]["CollectionResultsResponse"];
type RankingItem = components["schemas"]["RankingItemOut"];
type AnimeSummary = components["schemas"]["AnimeSummary"];

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

function extractError(error: unknown): string | null {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return null;
}

export default function CollectionDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const collectionId = Number(params.id);
  const validId = Number.isInteger(collectionId) && collectionId > 0;

  const [collection, setCollection] = useState<CollectionOut | null>(null);
  const [results, setResults] = useState<CollectionResultsResponse | null>(null);
  const [resultItems, setResultItems] = useState<RankingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingResults, setLoadingResults] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<AnimeSummary[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [dragIndex, setDragIndex] = useState<number | null>(null);

  useEffect(() => {
    if (!validId) return;
    let active = true;
    api
      .GET("/api/v1/collections/{collection_id}", {
        params: { path: { collection_id: collectionId } },
      })
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (response.status === 404) {
          setNotFound(true);
          setLoading(false);
          return;
        }
        if (response.status !== 200 || !data) {
          setError("Impossibile caricare la collezione. Riprova.");
          setLoading(false);
          return;
        }
        setCollection(data);
        setError(null);
        setLoading(false);
        if (data.kind === "DYNAMIC") {
          setLoadingResults(true);
          api
            .GET("/api/v1/collections/{collection_id}/results", {
              params: { path: { collection_id: collectionId }, query: { limit: 20 } },
            })
            .then(({ data: resultData, response: resultResponse, error: resultError }) => {
              if (!active) return;
              if (resultResponse.status === 200 && resultData) {
                setResults(resultData);
                setResultItems(resultData.items);
                setActionError(null);
              } else {
                setActionError(
                  extractError(resultError) ?? "Impossibile calcolare i risultati della collezione.",
                );
              }
              setLoadingResults(false);
            })
            .catch(() => {
              if (!active) return;
              setActionError("Impossibile contattare il server. Riprova.");
              setLoadingResults(false);
            });
        }
      })
      .catch(() => {
        if (!active) return;
        setError("Impossibile contattare il server. Riprova.");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [collectionId, reloadKey, router, validId]);

  function mapFailure(status: number, apiError: unknown, fallback: string): string {
    if (status === 409) {
      return "La collezione è stata aggiornata altrove: ricarica la pagina per applicare le modifiche.";
    }
    if (status === 400) return extractError(apiError) ?? fallback;
    if (status === 429) return "Troppe richieste: attendi qualche secondo e riprova.";
    if (status === 403) return "Permesso negato.";
    return fallback;
  }

  async function refreshCollection() {
    setReloadKey((key) => key + 1);
  }

  async function handleReorder(nextAnimeIds: number[], successMessage = "Ordine aggiornato.") {
    if (!collection) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.PUT(
        "/api/v1/collections/{collection_id}/order",
        {
          params: { path: { collection_id: collection.id } },
          body: { version: collection.version, animeIds: nextAnimeIds },
          headers: { "X-CSRFToken": csrfToken },
        },
      );
      if (response.status === 200 && data) {
        setCollection(data);
        setNotice(successMessage);
        return;
      }
      setActionError(mapFailure(response.status, apiError, "Impossibile riordinare la collezione."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  function moveItem(index: number, direction: -1 | 1) {
    if (!collection) return;
    const target = index + direction;
    const items = collection.items ?? [];
    if (target < 0 || target >= items.length) return;
    const ids = items.map((item) => item.animeId);
    [ids[index], ids[target]] = [ids[target], ids[index]];
    void handleReorder(ids);
  }

  function handleDrop(targetIndex: number) {
    if (!collection || dragIndex === null || dragIndex === targetIndex) {
      setDragIndex(null);
      return;
    }
    const ids = (collection.items ?? []).map((item) => item.animeId);
    const [moved] = ids.splice(dragIndex, 1);
    ids.splice(targetIndex, 0, moved);
    setDragIndex(null);
    void handleReorder(ids, "Ordine aggiornato tramite trascinamento.");
  }

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = searchQuery.trim();
    if (query.length < 2) {
      setActionError("Inserisci almeno 2 caratteri per cercare un anime.");
      return;
    }
    setSearching(true);
    setActionError(null);
    setNotice(null);
    try {
      const { data, response } = await api.GET("/api/v1/anime/search", {
        params: { query: { q: query, limit: 10 } },
      });
      if (response.status === 200 && data) {
        setSearchResults(data.items);
      } else {
        setActionError("Ricerca non riuscita. Riprova.");
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSearching(false);
    }
  }

  async function handleAddAnime(animeId: number) {
    if (!collection) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.POST(
        "/api/v1/collections/{collection_id}/items",
        {
          params: { path: { collection_id: collection.id } },
          body: { version: collection.version, animeId },
          headers: { "X-CSRFToken": csrfToken },
        },
      );
      if (response.status === 200 && data) {
        setCollection(data);
        setNotice("Anime aggiunto alla collezione.");
        return;
      }
      setActionError(mapFailure(response.status, apiError, "Impossibile aggiungere l'anime."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRemoveAnime(animeId: number) {
    if (!collection) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.DELETE(
        "/api/v1/collections/{collection_id}/items/{anime_id}",
        {
          params: {
            path: { collection_id: collection.id, anime_id: animeId },
            query: { version: collection.version },
          },
          headers: { "X-CSRFToken": csrfToken },
        },
      );
      if (response.status === 200 && data) {
        setCollection(data);
        setNotice("Anime rimosso dalla collezione.");
        return;
      }
      setActionError(mapFailure(response.status, apiError, "Impossibile rimuovere l'anime."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteCollection() {
    if (!collection) return;
    setSaving(true);
    setActionError(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response } = await api.DELETE("/api/v1/collections/{collection_id}", {
        params: { path: { collection_id: collection.id } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204 || response.status === 404) {
        router.push("/collections");
        return;
      }
      setActionError("Impossibile eliminare la collezione.");
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function loadMoreResults() {
    if (!collection || !results?.nextCursor || loadingMore) return;
    setLoadingMore(true);
    setActionError(null);
    try {
      const { data, response } = await api.GET(
        "/api/v1/collections/{collection_id}/results",
        {
          params: {
            path: { collection_id: collection.id },
            query: { limit: 20, cursor: results.nextCursor },
          },
        },
      );
      if (response.status === 200 && data) {
        setResults(data);
        setResultItems((previous) => [...previous, ...data.items]);
      } else {
        setActionError("Impossibile caricare altri risultati. Riprova.");
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setLoadingMore(false);
    }
  }

  if (!validId || notFound) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-xl font-semibold">Collezione non trovata</h1>
        <p className="mt-2 text-sm text-muted">La collezione richiesta non esiste o non è tua.</p>
        <Link
          href="/collections"
          className="mt-4 inline-block text-sm text-accent-strong underline-offset-4 hover:underline"
        >
          Torna alle collezioni
        </Link>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-64 animate-pulse rounded-lg bg-surface" />
        <div className="h-32 animate-pulse rounded-2xl border border-border bg-surface" />
        <p role="status" className="text-sm text-muted">
          Caricamento della collezione…
        </p>
      </div>
    );
  }

  if (error || !collection) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Collezione non disponibile</h1>
        <p role="alert" className="mt-2 text-sm text-muted">
          {error ?? "Errore imprevisto."}
        </p>
        <Button className="mt-4" onClick={() => void refreshCollection()}>
          Riprova
        </Button>
      </div>
    );
  }

  const isManual = collection.kind === "MANUAL";
  const items = collection.items ?? [];
  const dynamicSourceLabel =
    results?.source === "external"
      ? "Ranking esterno"
      : results?.source === "criterion"
        ? `Criterio: ${results.criterionLabel ?? ""}`
        : results?.source === "difference"
          ? "Sopra/sotto community esterna"
          : results?.source === "hidden-gems"
            ? "Hidden gems"
            : results?.source === "friends"
              ? "Ranking amici"
              : results?.source === "community"
                ? "Community interna"
                : "Ranking personale";

  return (
    <div className="space-y-6">
      <Link
        href="/collections"
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
      >
        ← Torna alle collezioni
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
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-balance text-3xl font-semibold tracking-tight">{collection.name}</h1>
            {collection.description ? (
              <p className="mt-2 text-sm text-muted">{collection.description}</p>
            ) : null}
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted">
              <span className="rounded-full border border-border px-2.5 py-1">
                {isManual ? "Ranking manuale" : "Filtro dinamico salvato"}
              </span>
              <span className="rounded-full border border-border px-2.5 py-1">
                {collection.visibility === "PRIVATE"
                  ? "Privata"
                  : collection.visibility === "FRIENDS"
                    ? "Amici"
                    : "Pubblica"}
              </span>
              <span className="rounded-full border border-border px-2.5 py-1">
                Versione {collection.version}
              </span>
            </div>
          </div>
          {!confirmDelete ? (
            <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(true)} disabled={saving}>
              Elimina collezione
            </Button>
          ) : (
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" onClick={() => void handleDeleteCollection()} disabled={saving}>
                {saving ? "Eliminazione…" : "Confermi: elimina"}
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(false)} disabled={saving}>
                Annulla
              </Button>
            </div>
          )}
        </div>
      </header>

      {isManual ? (
        <>
          <section aria-labelledby="titolo-ordine-manuale" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
            <h2 id="titolo-ordine-manuale" className="text-lg font-semibold">
              Ordine manuale
            </h2>
            <p className="mt-1 text-sm text-muted">
              L&apos;ordine è scelto da te e non cambia con i voti. Usa i pulsanti Su/Giù (accessibili da tastiera) oppure trascina gli elementi.
            </p>

            {items.length === 0 ? (
              <div className="mt-4 rounded-xl border border-dashed border-border bg-background/40 p-5">
                <p className="text-sm text-muted">
                  La collezione è vuota: cerca un anime qui sotto e aggiungilo.
                </p>
              </div>
            ) : (
              <ol className="mt-4 space-y-2.5">
                {items.map((item, index) => (
                  <li
                    key={item.animeId}
                    draggable
                    onDragStart={() => setDragIndex(index)}
                    onDragOver={(event) => event.preventDefault()}
                    onDrop={() => handleDrop(index)}
                    onDragEnd={() => setDragIndex(null)}
                    className={`rounded-2xl border bg-background/40 p-4 ${
                      dragIndex === index ? "border-accent" : "border-border"
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-3 sm:flex-nowrap">
                      <span
                        aria-label={`Posizione ${index + 1}`}
                        className="flex h-10 w-10 shrink-0 cursor-grab items-center justify-center rounded-xl border border-border bg-surface-strong text-sm font-semibold tabular-nums text-accent-strong"
                      >
                        {index + 1}
                      </span>
                      <div className="min-w-0 flex-1">
                        <Link
                          href={`/anime/${item.animeId}`}
                          className="block truncate text-base font-semibold hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                        >
                          {item.anime.titleDisplay}
                        </Link>
                        {item.anime.titleOriginal ? (
                          <p className="truncate text-sm text-muted">{item.anime.titleOriginal}</p>
                        ) : null}
                      </div>
                      <div className="flex shrink-0 flex-wrap gap-1">
                        <Button
                          variant="secondary"
                          size="sm"
                          aria-label={`Sposta su ${item.anime.titleDisplay}`}
                          onClick={() => moveItem(index, -1)}
                          disabled={saving || index === 0}
                        >
                          ↑ Su
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          aria-label={`Sposta giù ${item.anime.titleDisplay}`}
                          onClick={() => moveItem(index, 1)}
                          disabled={saving || index === items.length - 1}
                        >
                          ↓ Giù
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Rimuovi ${item.anime.titleDisplay}`}
                          onClick={() => void handleRemoveAnime(item.animeId)}
                          disabled={saving}
                        >
                          Rimuovi
                        </Button>
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section aria-labelledby="titolo-aggiungi-anime" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
            <h2 id="titolo-aggiungi-anime" className="text-lg font-semibold">
              Aggiungi un anime
            </h2>
            <form onSubmit={(event) => void handleSearch(event)} className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
              <div className="flex-1">
                <label htmlFor="collection-search" className={labelClass}>
                  Cerca un anime nel catalogo
                </label>
                <input
                  id="collection-search"
                  type="search"
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  className={inputClass}
                  placeholder="Titolo italiano, originale o alternativo…"
                />
              </div>
              <Button type="submit" variant="secondary" disabled={searching}>
                {searching ? "Ricerca…" : "Cerca"}
              </Button>
            </form>
            {searchResults !== null ? (
              searchResults.length === 0 ? (
                <p className="mt-4 text-sm text-muted">Nessun anime trovato nel catalogo locale.</p>
              ) : (
                <ul className="mt-4 space-y-2">
                  {searchResults.map((anime) => (
                    <li
                      key={anime.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3"
                    >
                      <div className="min-w-0">
                        <Link
                          href={`/anime/${anime.id}`}
                          className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                        >
                          {anime.titleDisplay}
                        </Link>
                        {anime.titleOriginal ? (
                          <p className="text-sm text-muted">{anime.titleOriginal}</p>
                        ) : null}
                      </div>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => void handleAddAnime(anime.id)}
                        disabled={saving}
                      >
                        Aggiungi
                      </Button>
                    </li>
                  ))}
                </ul>
              )
            ) : null}
          </section>
        </>
      ) : (
        <section aria-labelledby="titolo-risultati-dinamici" className="space-y-4">
          <div className="rounded-2xl border border-border bg-surface p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="titolo-risultati-dinamici" className="text-lg font-semibold">
                {loadingResults ? "Calcolo della collezione…" : dynamicSourceLabel}
              </h2>
              {results ? (
                <p className="text-sm text-muted">
                  {results.total} {results.total === 1 ? "risultato" : "risultati"} · scala{" "}
                  {results.scoreScale.min}–{results.scoreScale.max}
                </p>
              ) : null}
            </div>
            {results ? (
              <div className="mt-2 space-y-1 text-xs leading-5 text-muted">
                <p>
                  Ambito: <code className="rounded bg-background/60 px-1.5 py-0.5">{results.scope}</code>
                </p>
                {results.source === "external" ? (
                  <p>
                    Calcolato sugli snapshot di voti esterni già presenti nel catalogo locale, non sull&apos;intero catalogo del provider.
                  </p>
                ) : null}
                {results.source === "difference" ? (
                  <p>
                    Titoli con voto personale e snapshot esterno disponibile; differenza = voto personale − voto esterno. I titoli senza una delle due valutazioni sono esclusi.
                  </p>
                ) : null}
                {results.source === "hidden-gems" ? (
                  <p>
                    Titoli con snapshot esterno nel catalogo locale che rispettano le soglie salvate di voto minimo, popolarità massima e voti minimi; non è l&apos;intero catalogo del provider.
                  </p>
                ) : null}
                {results.source === "friends" ? (
                  <p>
                    Media semplice dei voti visibili degli amici accettati non bloccati; richieste pendenti e voti privati esclusi.
                  </p>
                ) : null}
                {results.source === "community" ? (
                  <p>
                    Media semplice dei voti con consenso aggregato esplicito, solo titoli con almeno 5 contribuenti distinti.
                  </p>
                ) : null}
                {results.source === "personal" ? (
                  <p>Calcolato sui tuoi titoli con voto personale, dopo i filtri salvati.</p>
                ) : null}
                {results.source === "criterion" ? (
                  <p>Calcolato sui tuoi titoli con il criterio secondario compilato, dopo i filtri salvati.</p>
                ) : null}
              </div>
            ) : null}
          </div>

          {loadingResults ? (
            <div className="space-y-3" aria-busy="true">
              <div className="h-20 animate-pulse rounded-2xl border border-border bg-surface" />
              <div className="h-20 animate-pulse rounded-2xl border border-border bg-surface" />
              <p role="status" className="text-sm text-muted">
                Calcolo dei risultati in corso…
              </p>
            </div>
          ) : results && resultItems.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-surface p-6">
              <p className="font-medium">Nessun titolo corrisponde ai filtri salvati.</p>
              <p className="mt-1 text-sm text-muted">
                Modifica i voti, i tag o i criteri dalla tua libreria: i risultati di questa collezione si aggiornano automaticamente.
              </p>
            </div>
          ) : results ? (
            <ol className="space-y-2.5">
              {resultItems.map((item) => {
                const score =
                  results.source === "difference"
                    ? item.difference
                    : results.source === "friends"
                      ? item.friendsScore
                      : results.source === "community"
                        ? item.communityScore
                        : results.source === "external" || results.source === "hidden-gems"
                          ? item.externalScore
                          : results.source === "criterion"
                            ? item.criterionScore
                            : item.personalScore;
                return (
                  <li
                    key={`${item.animeId}-${item.rank}`}
                    className="rounded-2xl border border-border bg-surface p-4"
                  >
                    <div className="flex items-center gap-3 sm:gap-4">
                      <span
                        aria-label={`Posizione ${item.rank}`}
                        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border bg-surface-strong text-sm font-semibold tabular-nums text-accent-strong"
                      >
                        {item.rank}
                      </span>
                      <div className="min-w-0 flex-1">
                        <Link
                          href={`/anime/${item.animeId}`}
                          className="block truncate text-base font-semibold hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                        >
                          {item.title}
                        </Link>
                        {item.titleOriginal ? (
                          <p className="truncate text-sm text-muted">{item.titleOriginal}</p>
                        ) : null}
                        <p className="mt-1 text-xs text-muted">
                          {[
                            item.startDate ? item.startDate.slice(0, 4) : null,
                            ["external", "difference", "hidden-gems"].includes(results.source) &&
                            item.externalProvider
                              ? `Fonte: ${item.externalProvider}`
                              : null,
                            results.source === "hidden-gems" && item.externalPopularity != null
                              ? `Popolarità ${formatScore(item.externalPopularity)}`
                              : null,
                            results.source === "difference" && item.personalScore != null
                              ? `Tuo voto: ${formatScore(item.personalScore)}`
                              : null,
                            results.source === "difference" && item.externalScore != null
                              ? `Esterno: ${formatScore(item.externalScore)}`
                              : null,
                            results.source === "friends" && item.friendsVoteCount != null
                              ? `${item.friendsVoteCount} ${item.friendsVoteCount === 1 ? "amico" : "amici"}`
                              : null,
                            results.source === "community" && item.communityVoteCount != null
                              ? `${item.communityVoteCount} contribuenti`
                              : null,
                            !["external", "difference", "hidden-gems", "friends", "community"].includes(
                              results.source,
                            ) && item.personalScore != null
                              ? `Voto personale: ${formatScore(item.personalScore)}`
                              : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="text-2xl font-semibold tabular-nums text-accent-strong">
                          {results.source === "difference"
                            ? `${(score ?? 0) > 0 ? "+" : (score ?? 0) < 0 ? "−" : ""}${formatScore(
                                score === null || score === undefined ? null : Math.abs(score),
                              )}`
                            : formatScore(score)}
                        </p>
                        <p className="text-xs text-muted">
                          {results.source === "difference"
                            ? "Differenza"
                            : results.source === "friends"
                              ? "Media amici"
                              : results.source === "community"
                                ? "Media community"
                                : results.source === "external" || results.source === "hidden-gems"
                                  ? "Voto esterno"
                                  : results.source === "criterion"
                                    ? "Voto criterio"
                                    : "Voto personale"}
                        </p>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : null}

          {results?.nextCursor ? (
            <div className="flex justify-center">
              <Button variant="secondary" onClick={() => void loadMoreResults()} disabled={loadingMore}>
                {loadingMore ? "Caricamento…" : "Carica altri risultati"}
              </Button>
            </div>
          ) : null}
        </section>
      )}
    </div>
  );
}
