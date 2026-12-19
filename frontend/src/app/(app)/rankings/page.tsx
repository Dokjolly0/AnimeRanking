"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, type components } from "@/lib/api/client";

type RankingResponse = components["schemas"]["RankingResponse"];
type RankingItem = components["schemas"]["RankingItemOut"];
type GenreOut = components["schemas"]["GenreOut"];
type RatingCriterion = components["schemas"]["RatingCriterionOut"];
type TagOut = components["schemas"]["TagOut"];

type SourceValue =
  | "personal"
  | "external"
  | "criterion"
  | "difference"
  | "hidden-gems"
  | "friends"
  | "community";
type TagMode = "all" | "any";
type SpoilerTagFilter = "include" | "exclude" | "only";
type DifferenceSign = "all" | "above" | "below" | "equal";
type GenreMode = "all" | "any";
type StatusValue = "" | components["schemas"]["Status"];
type FormatValue = "" | components["schemas"]["Format"];

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

const STATUS_OPTIONS: Array<{ value: StatusValue; label: string }> = [
  { value: "", label: "Qualsiasi stato" },
  { value: "PLANNING", label: "Da guardare" },
  { value: "WATCHING", label: "In visione" },
  { value: "COMPLETED", label: "Completato" },
  { value: "PAUSED", label: "In pausa" },
  { value: "DROPPED", label: "Abbandonato" },
];

const FORMAT_OPTIONS: Array<{ value: FormatValue; label: string }> = [
  { value: "", label: "Qualsiasi formato" },
  { value: "TV", label: "TV" },
  { value: "MOVIE", label: "Film" },
  { value: "OVA", label: "OVA" },
  { value: "ONA", label: "ONA" },
  { value: "SPECIAL", label: "Special" },
  { value: "OTHER", label: "Altro" },
  { value: "UNKNOWN", label: "Sconosciuto" },
];

const FORMAT_LABELS: Record<string, string> = {
  TV: "TV",
  MOVIE: "Film",
  OVA: "OVA",
  ONA: "ONA",
  SPECIAL: "Special",
  OTHER: "Altro",
  UNKNOWN: "Sconosciuto",
};

interface RankingFilters {
  source: SourceValue;
  genres: string[];
  genreMode: GenreMode;
  status: StatusValue;
  format: FormatValue;
  yearFrom: string;
  yearTo: string;
  provider: string;
  criterion: string;
  tagIds: number[];
  tagMode: TagMode;
  spoilerTags: SpoilerTagFilter;
  differenceSign: DifferenceSign;
  minExternalScore: string;
  maxPopularity: string;
  minVoteCount: string;
}

function defaultFilters(): RankingFilters {
  return {
    source: "personal",
    genres: [],
    genreMode: "all",
    status: "",
    format: "",
    yearFrom: "",
    yearTo: "",
    provider: "",
    criterion: "",
    tagIds: [],
    tagMode: "all",
    spoilerTags: "include",
    differenceSign: "all",
    minExternalScore: "",
    maxPopularity: "",
    minVoteCount: "",
  };
}

function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

function formatSigned(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const formatted = Math.abs(value).toLocaleString("it-IT", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 2,
  });
  if (value > 0) return `+${formatted}`;
  if (value < 0) return `−${formatted}`;
  return formatted;
}

function extractErrorMessage(error: unknown): string | null {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return null;
}

function buildQuery(filters: RankingFilters) {
  const yearFrom = filters.yearFrom.trim() ? Number(filters.yearFrom) : undefined;
  const yearTo = filters.yearTo.trim() ? Number(filters.yearTo) : undefined;
  return {
    source: filters.source,
    genres: filters.genres.length > 0 ? filters.genres.join(",") : undefined,
    genreMode: filters.genreMode,
    status: filters.status || undefined,
    format: filters.format || undefined,
    yearFrom,
    yearTo,
    provider:
      filters.source === "external" && filters.provider.trim()
        ? filters.provider.trim()
        : undefined,
    criterion:
      filters.source === "criterion" && filters.criterion.trim()
        ? filters.criterion.trim()
        : undefined,
    tags: filters.tagIds.length > 0 ? filters.tagIds.join(",") : undefined,
    tagMode: filters.tagMode,
    spoilerTags: filters.spoilerTags,
    differenceSign: filters.source === "difference" ? filters.differenceSign : undefined,
    minExternalScore:
      filters.source === "hidden-gems" && filters.minExternalScore.trim()
        ? Number(filters.minExternalScore)
        : undefined,
    maxPopularity:
      filters.source === "hidden-gems" && filters.maxPopularity.trim()
        ? Number(filters.maxPopularity)
        : undefined,
    minVoteCount:
      filters.source === "hidden-gems" && filters.minVoteCount.trim()
        ? Number(filters.minVoteCount)
        : undefined,
    limit: 20,
  };
}

function validateFilters(filters: RankingFilters): string | null {
  if (filters.source === "criterion" && !filters.criterion.trim()) {
    return "Seleziona un criterio secondario per il ranking.";
  }
  for (const [raw, label] of [
    [filters.yearFrom, "yearFrom"],
    [filters.yearTo, "yearTo"],
  ] as const) {
    if (raw.trim()) {
      const value = Number(raw);
      if (!Number.isInteger(value) || value < 1900 || value > 2100) {
        return `${label} deve essere un anno tra 1900 e 2100.`;
      }
    }
  }
  if (
    filters.yearFrom.trim() &&
    filters.yearTo.trim() &&
    Number(filters.yearFrom) > Number(filters.yearTo)
  ) {
    return "L'anno iniziale non può essere maggiore dell'anno finale.";
  }
  if (filters.source === "hidden-gems") {
    if (filters.minExternalScore.trim()) {
      const value = Number(filters.minExternalScore);
      if (!Number.isFinite(value) || value < 0 || value > 10) {
        return "Il voto esterno minimo deve essere un numero tra 0 e 10.";
      }
    }
    if (filters.maxPopularity.trim()) {
      const value = Number(filters.maxPopularity);
      if (!Number.isFinite(value) || value <= 0) {
        return "La popolarità massima deve essere un numero maggiore di zero.";
      }
    }
    if (filters.minVoteCount.trim()) {
      const value = Number(filters.minVoteCount);
      if (!Number.isInteger(value) || value < 0) {
        return "Il numero minimo di voti deve essere un intero non negativo.";
      }
    }
  }
  return null;
}

export default function RankingsPage() {
  const router = useRouter();
  const [draft, setDraft] = useState<RankingFilters>(() => defaultFilters());
  const [applied, setApplied] = useState<RankingFilters>(() => defaultFilters());
  const [genres, setGenres] = useState<GenreOut[]>([]);
  const [criteria, setCriteria] = useState<RatingCriterion[]>([]);
  const [allTags, setAllTags] = useState<TagOut[]>([]);
  const [data, setData] = useState<RankingResponse | null>(null);
  const [items, setItems] = useState<RankingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.GET("/api/v1/anime/genres"),
      api.GET("/api/v1/rating-criteria"),
      api.GET("/api/v1/tags"),
    ])
      .then(([genreResult, criteriaResult, tagsResult]) => {
        if (!active) return;
        if (genreResult.data) setGenres(genreResult.data);
        if (criteriaResult.data) setCriteria(criteriaResult.data);
        if (tagsResult.data) setAllTags(tagsResult.data);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    const query = buildQuery(applied);
    api
      .GET("/api/v1/rankings", {
        params: {
          query: {
            source: query.source,
            genres: query.genres,
            genreMode: query.genreMode,
            status: query.status,
            format: query.format,
            yearFrom: query.yearFrom,
            yearTo: query.yearTo,
            provider: query.provider,
            criterion: query.criterion,
            differenceSign: query.differenceSign,
            minExternalScore: query.minExternalScore,
            maxPopularity: query.maxPopularity,
            minVoteCount: query.minVoteCount,
            tags: query.tags,
            tagMode: query.tagMode,
            spoilerTags: query.spoilerTags,
            limit: query.limit,
          },
        },
      })
      .then(({ data: payload, response, error: apiError }) => {
        if (!active) return;
        if (response.status === 200 && payload) {
          setData(payload);
          setItems(payload.items);
          setError(null);
        } else if (response.status === 401) {
          router.replace("/login");
          return;
        } else if (response.status === 429) {
          setError("Troppe richieste: attendi qualche secondo e riprova.");
        } else if (response.status === 400 || response.status === 422) {
          setError(
            extractErrorMessage(apiError) ?? "Filtri non validi: controlla i valori inseriti.",
          );
        } else {
          setError("Impossibile caricare il ranking. Riprova.");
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
  }, [applied, reloadKey, router]);

  function updateDraft<K extends keyof RankingFilters>(key: K, value: RankingFilters[K]) {
    setDraft((previous) => ({ ...previous, [key]: value }));
  }

  function toggleGenre(slug: string, checked: boolean) {
    setDraft((previous) => ({
      ...previous,
      genres: checked
        ? [...new Set([...previous.genres, slug])]
        : previous.genres.filter((item) => item !== slug),
    }));
  }

  function toggleTag(tagId: number, checked: boolean) {
    setDraft((previous) => ({
      ...previous,
      tagIds: checked
        ? [...new Set([...previous.tagIds, tagId])]
        : previous.tagIds.filter((item) => item !== tagId),
    }));
  }

  function applyFilters(next: RankingFilters) {
    const message = validateFilters(next);
    if (message) {
      setFormError(message);
      return;
    }
    setFormError(null);
    setError(null);
    setLoading(true);
    setData(null);
    setItems([]);
    setApplied({ ...next });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    applyFilters(draft);
  }

  function handleReset() {
    const defaults = defaultFilters();
    setDraft(defaults);
    setFormError(null);
    setError(null);
    setLoading(true);
    setData(null);
    setItems([]);
    setApplied({ ...defaults });
  }

  async function loadMore() {
    if (!data?.nextCursor || loadingMore) return;
    setLoadingMore(true);
    setError(null);
    try {
      const query = buildQuery(applied);
      const { data: payload, response } = await api.GET("/api/v1/rankings", {
        params: {
          query: {
            source: query.source,
            genres: query.genres,
            genreMode: query.genreMode,
            status: query.status,
            format: query.format,
            yearFrom: query.yearFrom,
            yearTo: query.yearTo,
            provider: query.provider,
            criterion: query.criterion,
            differenceSign: query.differenceSign,
            minExternalScore: query.minExternalScore,
            maxPopularity: query.maxPopularity,
            minVoteCount: query.minVoteCount,
            tags: query.tags,
            tagMode: query.tagMode,
            spoilerTags: query.spoilerTags,
            limit: query.limit,
            cursor: data.nextCursor,
          },
        },
      });
      if (response.status === 200 && payload) {
        setData(payload);
        setItems((previous) => [...previous, ...payload.items]);
      } else if (response.status === 429) {
        setError("Troppe richieste: attendi qualche secondo e riprova.");
      } else {
        setError("Impossibile caricare altri risultati. Riprova.");
      }
    } catch {
      setError("Impossibile contattare il server. Riprova.");
    } finally {
      setLoadingMore(false);
    }
  }

  const isExternal = applied.source === "external";
  const isCriterion = applied.source === "criterion";
  const isDifference = applied.source === "difference";
  const isHiddenGems = applied.source === "hidden-gems";
  const isFriends = applied.source === "friends";
  const isCommunity = applied.source === "community";
  const isExternalLike = isExternal || isHiddenGems || isDifference;
  const criterionLabel = data?.criterionLabel ?? criteria.find((item) => item.key === applied.criterion)?.label ?? "Criterio";

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">Classifiche</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Ranking</h1>
          <p className="mt-1.5 text-sm text-muted">
            Classifiche personali, per criterio secondario, sopra/sotto la community esterna, hidden gems, amici, community interna o basate sui voti esterni presenti nel catalogo, generali o filtrate per genere.
          </p>
        </div>
      </header>

      <section aria-label="Filtri ranking" className="rounded-2xl border border-border bg-surface p-4 sm:p-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label htmlFor="rank-source" className={labelClass}>
                Sorgente
              </label>
              <select
                id="rank-source"
                value={draft.source}
                onChange={(event) => updateDraft("source", event.target.value as SourceValue)}
                className={inputClass}
              >
                <option value="personal">Personale (i miei voti)</option>
                <option value="criterion">Criterio secondario (v0.2)</option>
                <option value="difference">Sopra/sotto community (differenza)</option>
                <option value="hidden-gems">Hidden gems (voto alto, bassa popolarità)</option>
                <option value="friends">Amici (media dei voti visibili)</option>
                <option value="community">Community interna (voti con consenso)</option>
                <option value="external">Esterna (snapshot nel catalogo locale)</option>
              </select>
            </div>
            {isDifference ? (
              <div>
                <label htmlFor="rank-difference-sign" className={labelClass}>
                  Filtro differenza
                </label>
                <select
                  id="rank-difference-sign"
                  value={draft.differenceSign}
                  onChange={(event) =>
                    updateDraft("differenceSign", event.target.value as DifferenceSign)
                  }
                  className={inputClass}
                >
                  <option value="all">Tutte le differenze</option>
                  <option value="above">Sopra community (maggiore di 0)</option>
                  <option value="below">Sotto community (minore di 0)</option>
                  <option value="equal">In parità</option>
                </select>
              </div>
            ) : null}
            {isHiddenGems ? (
              <>
                <div>
                  <label htmlFor="rank-min-score" className={labelClass}>
                    Voto esterno minimo
                  </label>
                  <input
                    id="rank-min-score"
                    type="number"
                    min={0}
                    max={10}
                    step={0.1}
                    placeholder="default 8.0"
                    value={draft.minExternalScore}
                    onChange={(event) => updateDraft("minExternalScore", event.target.value)}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="rank-max-popularity" className={labelClass}>
                    Popolarità massima
                  </label>
                  <input
                    id="rank-max-popularity"
                    type="number"
                    min={0}
                    step={1}
                    placeholder="default 5000"
                    value={draft.maxPopularity}
                    onChange={(event) => updateDraft("maxPopularity", event.target.value)}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="rank-min-votes" className={labelClass}>
                    Voti minimi
                  </label>
                  <input
                    id="rank-min-votes"
                    type="number"
                    min={0}
                    step={1}
                    placeholder="default 100"
                    value={draft.minVoteCount}
                    onChange={(event) => updateDraft("minVoteCount", event.target.value)}
                    className={inputClass}
                  />
                </div>
              </>
            ) : null}
            {draft.source === "criterion" ? (
              <div>
                <label htmlFor="rank-criterion" className={labelClass}>
                  Criterio secondario
                </label>
                <select
                  id="rank-criterion"
                  value={draft.criterion}
                  onChange={(event) => updateDraft("criterion", event.target.value)}
                  className={inputClass}
                >
                  <option value="">Seleziona un criterio…</option>
                  {criteria.map((criterion) => (
                    <option key={criterion.key} value={criterion.key}>
                      {criterion.label}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}
            <div>
              <label htmlFor="rank-genre-mode" className={labelClass}>
                Combinazione generi
              </label>
              <select
                id="rank-genre-mode"
                value={draft.genreMode}
                onChange={(event) => updateDraft("genreMode", event.target.value as GenreMode)}
                className={inputClass}
              >
                <option value="all">Tutti i generi selezionati (AND)</option>
                <option value="any">Almeno un genere (OR)</option>
              </select>
            </div>
            <div>
              <label htmlFor="rank-status" className={labelClass}>
                Stato personale
              </label>
              <select
                id="rank-status"
                value={draft.status}
                onChange={(event) => updateDraft("status", event.target.value as StatusValue)}
                className={inputClass}
              >
                {STATUS_OPTIONS.map((option) => (
                  <option key={option.value || "all"} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="rank-format" className={labelClass}>
                Formato
              </label>
              <select
                id="rank-format"
                value={draft.format}
                onChange={(event) => updateDraft("format", event.target.value as FormatValue)}
                className={inputClass}
              >
                {FORMAT_OPTIONS.map((option) => (
                  <option key={option.value || "all"} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="rank-year-from" className={labelClass}>
                Anno da
              </label>
              <input
                id="rank-year-from"
                type="number"
                min={1900}
                max={2100}
                step={1}
                placeholder="es. 2020"
                value={draft.yearFrom}
                onChange={(event) => updateDraft("yearFrom", event.target.value)}
                className={inputClass}
              />
            </div>
            <div>
              <label htmlFor="rank-year-to" className={labelClass}>
                Anno a
              </label>
              <input
                id="rank-year-to"
                type="number"
                min={1900}
                max={2100}
                step={1}
                placeholder="es. 2026"
                value={draft.yearTo}
                onChange={(event) => updateDraft("yearTo", event.target.value)}
                className={inputClass}
              />
            </div>
            <div>
              <label htmlFor="rank-tag-mode" className={labelClass}>
                Combinazione tag
              </label>
              <select
                id="rank-tag-mode"
                value={draft.tagMode}
                onChange={(event) => updateDraft("tagMode", event.target.value as TagMode)}
                className={inputClass}
              >
                <option value="all">Tutti i tag selezionati (AND)</option>
                <option value="any">Almeno un tag (OR)</option>
              </select>
            </div>
            <div>
              <label htmlFor="rank-spoiler-tags" className={labelClass}>
                Tag spoiler
              </label>
              <select
                id="rank-spoiler-tags"
                value={draft.spoilerTags}
                onChange={(event) =>
                  updateDraft("spoilerTags", event.target.value as SpoilerTagFilter)
                }
                className={inputClass}
              >
                <option value="include">Includi tutti</option>
                <option value="exclude">Escludi tag spoiler</option>
                <option value="only">Solo tag spoiler</option>
              </select>
            </div>
            {["external", "difference", "hidden-gems"].includes(draft.source) ? (
              <div className="sm:col-span-2 lg:col-span-3">
                <label htmlFor="rank-provider" className={labelClass}>
                  Provider esterno (opzionale)
                </label>
                <input
                  id="rank-provider"
                  type="text"
                  maxLength={50}
                  placeholder="es. fake, mal…"
                  value={draft.provider}
                  onChange={(event) => updateDraft("provider", event.target.value)}
                  className={inputClass}
                />
              </div>
            ) : null}
          </div>

          <fieldset>
            <legend className={labelClass}>Generi</legend>
            <div className="flex max-h-40 flex-wrap gap-2 overflow-y-auto rounded-xl border border-border bg-background/40 p-3">
              {genres.map((genre) => {
                const checked = draft.genres.includes(genre.slug);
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
              {genres.length === 0 ? <p className="text-sm text-muted">Nessun genere disponibile.</p> : null}
            </div>
          </fieldset>

          {allTags.length > 0 ? (
            <fieldset>
              <legend className={labelClass}>Tag personali</legend>
              <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-background/40 p-3">
                {allTags.map((tag) => {
                  const checked = draft.tagIds.includes(tag.id);
                  return (
                    <label
                      key={tag.id}
                      className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${
                        checked
                          ? "border-accent bg-accent/15 text-accent-strong"
                          : "border-border text-muted hover:border-accent/60 hover:text-foreground"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(event) => toggleTag(tag.id, event.target.checked)}
                        className="h-4 w-4 accent-[var(--accent)]"
                      />
                      {tag.name}
                      {tag.spoiler ? (
                        <span className="rounded-full border border-amber-400/40 bg-amber-950/30 px-1.5 py-0.5 text-[11px] text-amber-100">
                          Spoiler
                        </span>
                      ) : null}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ) : null}

          {formError ? (
            <p role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
              {formError}
            </p>
          ) : null}

          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={loading}>
              {loading ? "Calcolo…" : "Mostra ranking"}
            </Button>
            <Button type="button" variant="ghost" onClick={handleReset} disabled={loading}>
              Azzera filtri
            </Button>
          </div>
        </form>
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
              setItems([]);
              setData(null);
              setReloadKey((key) => key + 1);
            }}
          >
            Riprova
          </button>
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-3" aria-busy="true">
          {[0, 1, 2, 3].map((item) => (
            <div key={item} className="h-20 animate-pulse rounded-2xl border border-border bg-surface" />
          ))}
          <p role="status" className="text-sm text-muted">
            Calcolo del ranking in corso…
          </p>
        </div>
      ) : data ? (
        <section aria-labelledby="titolo-risultati-ranking" className="space-y-4">
          <div className="flex flex-col gap-2 rounded-2xl border border-border bg-surface p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="titolo-risultati-ranking" className="text-lg font-semibold">
                {data.source === "personal"
                  ? "Ranking personale"
                  : data.source === "criterion"
                    ? `Ranking per criterio: ${criterionLabel}`
                    : data.source === "difference"
                      ? "Sopra/sotto community esterna"
                      : data.source === "hidden-gems"
                        ? "Hidden gems"
                        : data.source === "friends"
                          ? "Ranking amici"
                          : data.source === "community"
                            ? "Community interna"
                            : "Ranking esterno"}
              </h2>
              <p className="text-sm text-muted">
                {data.total} {data.total === 1 ? "risultato" : "risultati"} · scala {data.scoreScale.min}–{data.scoreScale.max}
              </p>
            </div>
            <p className="text-xs leading-5 text-muted">
              Ambito: <code className="rounded bg-background/60 px-1.5 py-0.5">{data.scope}</code>
              {isDifference
                ? " — titoli della tua libreria con voto personale e uno snapshot esterno disponibile; differenza = voto personale − voto esterno (i titoli senza una delle due valutazioni sono esclusi)."
                : isHiddenGems
                  ? " — titoli con snapshot esterno nel catalogo locale che rispettano le soglie esplicite di voto, popolarità massima e voti minimi; non rappresenta l'intero catalogo del provider."
                  : isFriends
                    ? " — media semplice dei voti che i tuoi amici accettati, attivi e non bloccati hanno scelto di condividere; richieste pendenti e voti privati sono esclusi."
                    : isCommunity
                      ? " — media semplice dei soli voti con consenso aggregato esplicito; mostra solo titoli con almeno 5 contribuenti distinti e nessun voto individuale."
                      : isExternal
                        ? " — calcolato sugli snapshot di voti esterni già presenti nel catalogo locale, non sull'intero catalogo del provider."
                        : isCriterion
                          ? " — calcolato sui titoli della tua libreria con questo criterio secondario compilato, dopo i filtri selezionati."
                          : " — calcolato sui titoli della tua libreria con un voto personale, dopo i filtri selezionati."}
            </p>
          </div>

          {items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-surface p-6">
              <p className="font-medium">Nessun titolo corrisponde ai filtri selezionati.</p>
              <p className="mt-1 text-sm text-muted">
                {data.source === "personal"
                  ? "Prova ad allargare i filtri o a valutare nuovi titoli dalla tua libreria."
                  : data.source === "criterion"
                    ? "Prova ad allargare i filtri o a compilare questo criterio secondario dalla scheda di un anime."
                    : data.source === "difference"
                      ? "Servono titoli con voto personale e uno snapshot esterno disponibile; prova ad allargare il filtro differenza o i generi."
                      : data.source === "hidden-gems"
                        ? "Nessuno snapshot esterno rispetta queste soglie: prova ad abbassare il voto minimo o ad aumentare popolarità massima/voti minimi."
                        : data.source === "friends"
                          ? "Nessun amico accettato ha voti visibili per questi filtri: verifica le amicizie e le rispettive impostazioni privacy dei voti."
                          : data.source === "community"
                            ? "La community interna non è attiva oppure nessun titolo raggiunge la soglia di 5 contribuenti con consenso per questi filtri."
                            : "Potrebbero non esserci ancora voti esterni nel catalogo per questi filtri, oppure il provider non è configurato."}
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button variant="secondary" size="sm" onClick={handleReset}>
                  Azzera filtri
                </Button>
                <Link
                  href="/explore"
                  className="inline-flex h-8 items-center rounded-lg border border-border bg-surface-strong px-3 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                >
                  Vai a Esplora
                </Link>
              </div>
            </div>
          ) : (
            <ol className="space-y-2.5">
              {items.map((item) => {
                const score = isDifference
                  ? item.difference
                  : isFriends
                    ? item.friendsScore
                    : isCommunity
                      ? item.communityScore
                      : isExternalLike
                        ? item.externalScore
                        : isCriterion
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
                            FORMAT_LABELS[item.format] ?? item.format,
                            item.startDate ? item.startDate.slice(0, 4) : null,
                            isExternalLike && item.externalProvider
                              ? `Fonte: ${item.externalProvider}`
                              : null,
                            isExternalLike && item.externalVoteCount != null
                              ? `${item.externalVoteCount.toLocaleString("it-IT")} voti`
                              : null,
                            isHiddenGems && item.externalPopularity != null
                              ? `Popolarità ${formatScore(item.externalPopularity)}`
                              : null,
                            isFriends && item.friendsVoteCount != null
                              ? `${item.friendsVoteCount} ${item.friendsVoteCount === 1 ? "amico" : "amici"}`
                              : null,
                            isCommunity && item.communityVoteCount != null
                              ? `${item.communityVoteCount} contribuenti`
                              : null,
                            isDifference && item.personalScore != null
                              ? `Tuo voto: ${formatScore(item.personalScore)}`
                              : null,
                            isDifference && item.externalScore != null
                              ? `Esterno: ${formatScore(item.externalScore)}`
                              : null,
                            isExternal && item.personalScore != null
                              ? `Il tuo voto: ${formatScore(item.personalScore)}`
                              : null,
                            isCriterion && item.personalScore != null
                              ? `Voto personale: ${formatScore(item.personalScore)}`
                              : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="text-2xl font-semibold tabular-nums text-accent-strong">
                          {isDifference ? formatSigned(score) : formatScore(score)}
                        </p>
                        <p className="text-xs text-muted">
                          {isDifference
                            ? "Differenza"
                            : isFriends
                              ? "Media amici"
                              : isCommunity
                                ? "Media community"
                                : isExternalLike
                                  ? "Voto esterno"
                                  : isCriterion
                                    ? "Voto criterio"
                                    : "Voto personale"}
                        </p>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}

          {data.nextCursor ? (
            <div className="flex justify-center">
              <Button variant="secondary" onClick={() => void loadMore()} disabled={loadingMore}>
                {loadingMore ? "Caricamento…" : "Carica altri risultati"}
              </Button>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
