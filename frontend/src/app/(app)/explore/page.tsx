"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type AnimeSummary = components["schemas"]["AnimeSummary"];
type AnimeCreateRequest = components["schemas"]["AnimeCreateRequest"];
type GenreOut = components["schemas"]["GenreOut"];

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

const FORMAT_OPTIONS = [
  { value: "TV", label: "TV" },
  { value: "MOVIE", label: "Film" },
  { value: "OVA", label: "OVA" },
  { value: "ONA", label: "ONA" },
  { value: "SPECIAL", label: "Special" },
  { value: "OTHER", label: "Altro" },
  { value: "UNKNOWN", label: "Sconosciuto" },
] as const;

const RELEASE_STATUS_OPTIONS = [
  { value: "AIRING", label: "In corso" },
  { value: "FINISHED", label: "Concluso" },
  { value: "ANNOUNCED", label: "Annunciato" },
  { value: "OTHER", label: "Altro" },
  { value: "UNKNOWN", label: "Sconosciuto" },
] as const;

type ReleaseStatusValue = (typeof RELEASE_STATUS_OPTIONS)[number]["value"];
type FormatValue = (typeof FORMAT_OPTIONS)[number]["value"];

const FORMAT_LABELS: Record<string, string> = Object.fromEntries(
  FORMAT_OPTIONS.map((option) => [option.value, option.label]),
);

interface QuickAddForm {
  titleDisplay: string;
  titleOriginal: string;
  alternativeTitles: string;
  format: FormatValue;
  releaseStatus: ReleaseStatusValue;
  startDate: string;
  episodeCount: string;
  durationMinutes: string;
  coverUrl: string;
  synopsis: string;
  genreSlugs: string[];
}

function emptyForm(prefillTitle = ""): QuickAddForm {
  return {
    titleDisplay: prefillTitle,
    titleOriginal: "",
    alternativeTitles: "",
    format: "TV",
    releaseStatus: "UNKNOWN",
    startDate: "",
    episodeCount: "",
    durationMinutes: "",
    coverUrl: "",
    synopsis: "",
    genreSlugs: [],
  };
}

function extractErrorMessage(error: unknown): string | null {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown }; detail?: unknown };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return null;
}

export default function ExplorePage() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [lastQuery, setLastQuery] = useState("");
  const [items, setItems] = useState<AnimeSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  const [canAdd, setCanAdd] = useState(false);
  const [genres, setGenres] = useState<GenreOut[]>([]);
  const [showQuickAdd, setShowQuickAdd] = useState(false);
  const [form, setForm] = useState<QuickAddForm>(() => emptyForm());
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/me")
      .then(({ data }) => {
        if (!active || !data) return;
        if (data.roleLabel === "Super Admin") {
          setCanAdd(true);
          api
            .GET("/api/v1/anime/genres")
            .then(({ data: genreData }) => {
              if (active && genreData) setGenres(genreData);
            })
            .catch(() => undefined);
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  async function runSearch(searchQuery: string, cursor: string | null) {
    const trimmed = searchQuery.trim();
    if (trimmed.length < 2) {
      setItems([]);
      setTotal(0);
      setNextCursor(null);
      setSearched(true);
      setLastQuery(trimmed);
      setError("Inserisci almeno 2 caratteri per cercare nel catalogo.");
      return;
    }
    setError(null);
    if (cursor) {
      setLoadingMore(true);
    } else {
      setLoading(true);
      setSearched(true);
      setLastQuery(trimmed);
    }
    try {
      const { data, response } = await api.GET("/api/v1/anime/search", {
        params: {
          query: {
            q: trimmed,
            limit: 20,
            cursor: cursor ?? undefined,
          },
        },
      });
      if (response.status === 200 && data) {
        setItems((previous) => (cursor ? [...previous, ...data.items] : data.items));
        setTotal(data.total);
        setNextCursor(data.nextCursor ?? null);
      } else if (response.status === 401) {
        router.replace("/login");
      } else {
        setError("Ricerca non riuscita. Riprova.");
      }
    } catch {
      setError("Impossibile contattare il server. Riprova.");
    } finally {
      setLoading(false);
      setLoadingMore(false);
    }
  }

  function handleSearchSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void runSearch(query, null);
  }

  function openQuickAdd(prefill = "") {
    setForm(emptyForm(prefill));
    setFormError(null);
    setShowQuickAdd(true);
  }

  function updateField<K extends keyof QuickAddForm>(key: K, value: QuickAddForm[K]) {
    setForm((previous) => ({ ...previous, [key]: value }));
  }

  function toggleGenre(slug: string, checked: boolean) {
    setForm((previous) => ({
      ...previous,
      genreSlugs: checked
        ? [...new Set([...previous.genreSlugs, slug])]
        : previous.genreSlugs.filter((item) => item !== slug),
    }));
  }

  async function handleQuickAddSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    const titleDisplay = form.titleDisplay.trim();
    if (!titleDisplay) {
      setFormError("Il titolo è obbligatorio.");
      return;
    }
    const episodeCount = form.episodeCount.trim() ? Number(form.episodeCount) : undefined;
    const durationMinutes = form.durationMinutes.trim() ? Number(form.durationMinutes) : undefined;
    if (episodeCount !== undefined && (!Number.isInteger(episodeCount) || episodeCount < 1)) {
      setFormError("Il numero di episodi deve essere un intero positivo.");
      return;
    }
    if (durationMinutes !== undefined && (!Number.isInteger(durationMinutes) || durationMinutes < 1)) {
      setFormError("La durata deve essere un intero positivo (minuti).");
      return;
    }
    const alternativeTitles = form.alternativeTitles
      .split("\n")
      .map((value) => value.trim())
      .filter(Boolean);
    const payload: AnimeCreateRequest = {
      titleDisplay,
      titleOriginal: form.titleOriginal.trim(),
      alternativeTitles,
      format: form.format,
      releaseStatus: form.releaseStatus,
      genreSlugs: form.genreSlugs,
      adultContent: false,
      synopsis: form.synopsis.trim(),
      ...(form.startDate ? { startDate: form.startDate } : {}),
      ...(episodeCount !== undefined ? { episodeCount } : {}),
      ...(durationMinutes !== undefined ? { durationMinutes } : {}),
      ...(form.coverUrl.trim() ? { coverUrl: form.coverUrl.trim() } : {}),
    };
    setSubmitting(true);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.POST("/api/v1/anime", {
        body: payload,
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201 && data) {
        router.push(`/anime/${data.id}`);
        return;
      }
      if (response.status === 403) {
        setFormError("Solo il proprietario può aggiungere anime al catalogo.");
      } else if (response.status === 429) {
        setFormError("Troppe richieste. Attendi qualche secondo e riprova.");
      } else {
        setFormError(
          extractErrorMessage(apiError) ?? "Controlla i campi inseriti e riprova.",
        );
      }
    } catch {
      setFormError("Impossibile contattare il server. Riprova.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">Catalogo</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Esplora</h1>
          <p className="mt-1.5 text-sm text-muted">
            Cerca per titolo italiano, originale o alternativo, senza distinzione di maiuscole, accenti o punteggiatura.
          </p>
        </div>
        {canAdd ? (
          <Button variant="secondary" size="sm" onClick={() => openQuickAdd(lastQuery || "")}>
            Aggiungi anime mancante
          </Button>
        ) : null}
      </header>

      <section aria-label="Ricerca nel catalogo" className="rounded-2xl border border-border bg-surface p-4 sm:p-5">
        <form onSubmit={handleSearchSubmit} className="flex flex-col gap-3 sm:flex-row" role="search">
          <div className="flex-1">
            <label htmlFor="catalog-search" className="sr-only">
              Cerca un anime nel catalogo
            </label>
            <input
              id="catalog-search"
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Es. Kaguya-sama, Romance, Titolo…"
              className={inputClass}
              autoComplete="off"
            />
          </div>
          <Button type="submit" disabled={loading} className="sm:w-32">
            {loading ? "Ricerca…" : "Cerca"}
          </Button>
        </form>
        {error ? (
          <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
            {error}
          </div>
        ) : null}
      </section>

      {showQuickAdd && canAdd ? (
        <section aria-labelledby="titolo-aggiunta-rapida" className="rounded-2xl border border-accent/40 bg-surface p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 id="titolo-aggiunta-rapida" className="text-lg font-semibold">
                Aggiungi un anime mancante
              </h2>
              <p className="mt-1 text-sm text-muted">
                Il record viene creato nel catalogo locale come voce manuale; potrà essere collegato a un provider in seguito.
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setShowQuickAdd(false)} disabled={submitting}>
              Annulla
            </Button>
          </div>

          {formError ? (
            <div role="alert" className="mt-4 rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
              {formError}
            </div>
          ) : null}

          <form onSubmit={(event) => void handleQuickAddSubmit(event)} className="mt-5 space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label htmlFor="qa-title" className={labelClass}>
                  Titolo visualizzato <span aria-hidden="true">*</span>
                </label>
                <input
                  id="qa-title"
                  type="text"
                  required
                  maxLength={255}
                  value={form.titleDisplay}
                  onChange={(event) => updateField("titleDisplay", event.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="qa-original" className={labelClass}>
                  Titolo originale
                </label>
                <input
                  id="qa-original"
                  type="text"
                  maxLength={255}
                  value={form.titleOriginal}
                  onChange={(event) => updateField("titleOriginal", event.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="qa-cover" className={labelClass}>
                  URL copertina (opzionale, http/https)
                </label>
                <input
                  id="qa-cover"
                  type="url"
                  maxLength={500}
                  placeholder="https://…"
                  value={form.coverUrl}
                  onChange={(event) => updateField("coverUrl", event.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="qa-format" className={labelClass}>
                  Formato
                </label>
                <select
                  id="qa-format"
                  value={form.format}
                  onChange={(event) => updateField("format", event.target.value as FormatValue)}
                  className={inputClass}
                >
                  {FORMAT_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="qa-status" className={labelClass}>
                  Stato di pubblicazione
                </label>
                <select
                  id="qa-status"
                  value={form.releaseStatus}
                  onChange={(event) =>
                    updateField("releaseStatus", event.target.value as ReleaseStatusValue)
                  }
                  className={inputClass}
                >
                  {RELEASE_STATUS_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="qa-start-date" className={labelClass}>
                  Data di inizio uscita
                </label>
                <input
                  id="qa-start-date"
                  type="date"
                  value={form.startDate}
                  onChange={(event) => updateField("startDate", event.target.value)}
                  className={inputClass}
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="qa-episodes" className={labelClass}>
                    Episodi
                  </label>
                  <input
                    id="qa-episodes"
                    type="number"
                    min={1}
                    step={1}
                    value={form.episodeCount}
                    onChange={(event) => updateField("episodeCount", event.target.value)}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="qa-duration" className={labelClass}>
                    Durata (min)
                  </label>
                  <input
                    id="qa-duration"
                    type="number"
                    min={1}
                    step={1}
                    value={form.durationMinutes}
                    onChange={(event) => updateField("durationMinutes", event.target.value)}
                    className={inputClass}
                  />
                </div>
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="qa-alternatives" className={labelClass}>
                  Titoli alternativi e sinonimi (uno per riga)
                </label>
                <textarea
                  id="qa-alternatives"
                  rows={2}
                  value={form.alternativeTitles}
                  onChange={(event) => updateField("alternativeTitles", event.target.value)}
                  className={inputClass}
                />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="qa-synopsis" className={labelClass}>
                  Sinossi
                </label>
                <textarea
                  id="qa-synopsis"
                  rows={3}
                  maxLength={10000}
                  value={form.synopsis}
                  onChange={(event) => updateField("synopsis", event.target.value)}
                  className={inputClass}
                />
              </div>
            </div>

            <fieldset>
              <legend className="mb-2 text-sm font-medium text-foreground">Generi</legend>
              <div className="flex max-h-44 flex-wrap gap-2 overflow-y-auto rounded-xl border border-border bg-background/40 p-3">
                {genres.map((genre) => {
                  const checked = form.genreSlugs.includes(genre.slug);
                  return (
                    <label
                      key={genre.slug}
                      className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${
                        checked
                          ? "border-accent bg-accent/15 text-accent-strong"
                          : "border-border text-muted hover:border-accent/60 hover:text-foreground"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(event) => toggleGenre(genre.slug, event.target.checked)}
                        className="h-4 w-4 accent-[var(--accent)]"
                      />
                      {genre.displayName}
                    </label>
                  );
                })}
                {genres.length === 0 ? (
                  <p className="text-sm text-muted">Nessun genere disponibile.</p>
                ) : null}
              </div>
            </fieldset>

            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={submitting}>
                {submitting ? "Creazione…" : "Crea anime nel catalogo"}
              </Button>
              <p className="text-xs text-muted">
                I campi con <span aria-hidden="true">*</span> sono obbligatori. Il titolo viene normalizzato per la ricerca.
              </p>
            </div>
          </form>
        </section>
      ) : null}

      <section aria-labelledby="titolo-risultati" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="titolo-risultati" className="text-lg font-semibold">
            {searched && lastQuery ? `Risultati per «${lastQuery}»` : "Catalogo"}
          </h2>
          {searched && total > 0 ? (
            <p className="text-sm text-muted">
              {total} {total === 1 ? "titolo trovato" : "titoli trovati"}
            </p>
          ) : null}
        </div>

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-busy="true">
            {[0, 1, 2].map((item) => (
              <div key={item} className="h-36 animate-pulse rounded-2xl border border-border bg-surface" />
            ))}
            <p role="status" className="sr-only">
              Ricerca in corso…
            </p>
          </div>
        ) : null}

        {!loading && searched && items.length === 0 && !error ? (
          <div className="rounded-2xl border border-dashed border-border bg-surface p-6">
            <p className="font-medium">Nessun anime trovato nel catalogo locale.</p>
            <p className="mt-1 text-sm text-muted">
              Prova con un altro titolo, controlla i sinonimi oppure aggiungi il record mancante.
            </p>
            {canAdd ? (
              <Button className="mt-4" variant="secondary" onClick={() => openQuickAdd(lastQuery)}>
                Aggiungi «{lastQuery}» al catalogo
              </Button>
            ) : null}
          </div>
        ) : null}

        {!loading && !searched ? (
          <div className="rounded-2xl border border-dashed border-border bg-surface p-6 text-sm text-muted">
            Inserisci almeno 2 caratteri e premi Cerca per esplorare il catalogo. Puoi aprire la scheda di un titolo per
            aggiungerlo alla tua libreria, votarlo e seguirne il progresso.
          </div>
        ) : null}

        {items.length > 0 ? (
          <>
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {items.map((anime) => (
                <li key={anime.id}>
                  <Link
                    href={`/anime/${anime.id}`}
                    className="flex h-full flex-col rounded-2xl border border-border bg-surface p-5 transition-colors hover:border-accent/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-base font-semibold leading-snug text-foreground">
                        {anime.titleDisplay}
                      </h3>
                      {anime.origin === "MANUAL" ? (
                        <span className="shrink-0 rounded-full border border-border px-2 py-0.5 text-[11px] text-muted">
                          Locale
                        </span>
                      ) : null}
                    </div>
                    {anime.titleOriginal ? (
                      <p className="mt-1 text-sm text-muted">{anime.titleOriginal}</p>
                    ) : null}
                    <p className="mt-3 text-xs text-muted">
                      {[
                        FORMAT_LABELS[anime.format] ?? anime.format,
                        anime.startDate ? anime.startDate.slice(0, 4) : null,
                        anime.episodeCount ? `${anime.episodeCount} ep.` : null,
                      ]
                        .filter(Boolean)
                        .join(" · ") || "Metadati non disponibili"}
                    </p>
                    {anime.genres.length > 0 ? (
                      <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Generi">
                        {anime.genres.map((genre) => (
                          <li
                            key={genre.slug}
                            className="rounded-full border border-border bg-background/50 px-2.5 py-0.5 text-xs text-muted"
                          >
                            {genre.displayName}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </Link>
                </li>
              ))}
            </ul>
            {nextCursor ? (
              <div className="flex justify-center">
                <Button
                  variant="secondary"
                  onClick={() => void runSearch(lastQuery, nextCursor)}
                  disabled={loadingMore}
                >
                  {loadingMore ? "Caricamento…" : "Carica altri risultati"}
                </Button>
              </div>
            ) : null}
          </>
        ) : null}
      </section>
    </div>
  );
}
