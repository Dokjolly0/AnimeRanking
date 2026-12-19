"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type CollectionOut = components["schemas"]["CollectionOut"];
type GenreOut = components["schemas"]["GenreOut"];
type RatingCriterion = components["schemas"]["RatingCriterionOut"];
type TagOut = components["schemas"]["TagOut"];
type CollectionKind = "MANUAL" | "DYNAMIC";
type CollectionVisibility = "PRIVATE" | "FRIENDS" | "PUBLIC";
type SourceValue =
  | "personal"
  | "external"
  | "criterion"
  | "difference"
  | "hidden-gems"
  | "friends"
  | "community";
type DifferenceSign = "all" | "above" | "below" | "equal";

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

function extractError(error: unknown): string | null {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return null;
}

export default function CollectionsPage() {
  const router = useRouter();
  const [collections, setCollections] = useState<CollectionOut[]>([]);
  const [genres, setGenres] = useState<GenreOut[]>([]);
  const [criteria, setCriteria] = useState<RatingCriterion[]>([]);
  const [tags, setTags] = useState<TagOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [kind, setKind] = useState<CollectionKind>("MANUAL");
  const [visibility, setVisibility] = useState<CollectionVisibility>("PRIVATE");
  const [source, setSource] = useState<SourceValue>("personal");
  const [criterion, setCriterion] = useState("");
  const [genreIds, setGenreIds] = useState<string[]>([]);
  const [genreMode, setGenreMode] = useState<"all" | "any">("all");
  const [status, setStatus] = useState("");
  const [favorite, setFavorite] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [animeFormat, setAnimeFormat] = useState("");
  const [provider, setProvider] = useState("");
  const [differenceSign, setDifferenceSign] = useState<DifferenceSign>("all");
  const [minExternalScore, setMinExternalScore] = useState("");
  const [maxPopularity, setMaxPopularity] = useState("");
  const [minVoteCount, setMinVoteCount] = useState("");
  const [tagIds, setTagIds] = useState<number[]>([]);
  const [tagMode, setTagMode] = useState<"all" | "any">("all");
  const [spoilerTags, setSpoilerTags] = useState<"include" | "exclude" | "only">("include");

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/collections")
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (response.status === 200 && data) {
          setCollections(data);
          setError(null);
        } else {
          setError("Impossibile caricare le collezioni. Riprova.");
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
  }, [router]);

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
        if (tagsResult.data) setTags(tagsResult.data);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  async function handleDelete(collectionId: number) {
    setError(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response } = await api.DELETE("/api/v1/collections/{collection_id}", {
        params: { path: { collection_id: collectionId } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204 || response.status === 404) {
        setCollections((previous) => previous.filter((item) => item.id !== collectionId));
        return;
      }
      setError("Impossibile eliminare la collezione.");
    } catch {
      setError("Impossibile contattare il server. Riprova.");
    }
  }

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    if (!name.trim()) {
      setFormError("Il nome della collezione è obbligatorio.");
      return;
    }
    let filterConfig: Record<string, unknown> | undefined;
    if (kind === "DYNAMIC") {
      if (source === "criterion" && !criterion) {
        setFormError("Seleziona un criterio secondario per la collezione dinamica.");
        return;
      }
      const parsedYearFrom = yearFrom.trim() ? Number(yearFrom) : null;
      const parsedYearTo = yearTo.trim() ? Number(yearTo) : null;
      if (
        (parsedYearFrom !== null && (!Number.isInteger(parsedYearFrom) || parsedYearFrom < 1900 || parsedYearFrom > 2100)) ||
        (parsedYearTo !== null && (!Number.isInteger(parsedYearTo) || parsedYearTo < 1900 || parsedYearTo > 2100))
      ) {
        setFormError("Gli anni devono essere interi tra 1900 e 2100.");
        return;
      }
      if (parsedYearFrom !== null && parsedYearTo !== null && parsedYearFrom > parsedYearTo) {
        setFormError("L'anno iniziale non può essere maggiore dell'anno finale.");
        return;
      }
      const parsedMinScore =
        source === "hidden-gems" && minExternalScore.trim() ? Number(minExternalScore) : null;
      const parsedMaxPopularity =
        source === "hidden-gems" && maxPopularity.trim() ? Number(maxPopularity) : null;
      const parsedMinVotes =
        source === "hidden-gems" && minVoteCount.trim() ? Number(minVoteCount) : null;
      if (
        parsedMinScore !== null &&
        (!Number.isFinite(parsedMinScore) || parsedMinScore < 0 || parsedMinScore > 10)
      ) {
        setFormError("Il voto esterno minimo deve essere un numero tra 0 e 10.");
        return;
      }
      if (parsedMaxPopularity !== null && (!Number.isFinite(parsedMaxPopularity) || parsedMaxPopularity <= 0)) {
        setFormError("La popolarità massima deve essere un numero maggiore di zero.");
        return;
      }
      if (parsedMinVotes !== null && (!Number.isInteger(parsedMinVotes) || parsedMinVotes < 0)) {
        setFormError("Il numero minimo di voti deve essere un intero non negativo.");
        return;
      }
      filterConfig = {
        schemaVersion: 1,
        source,
        genres: genreIds,
        genreMode,
        status: status || null,
        favorite: favorite === "" ? null : favorite === "true",
        yearFrom: parsedYearFrom,
        yearTo: parsedYearTo,
        format: animeFormat || null,
        provider:
          ["external", "difference", "hidden-gems"].includes(source) && provider.trim()
            ? provider.trim()
            : null,
        criterion: source === "criterion" ? criterion : null,
        tags: tagIds,
        tagMode,
        spoilerTags,
        differenceSign: source === "difference" ? differenceSign : "all",
        minExternalScore: parsedMinScore,
        maxPopularity: parsedMaxPopularity,
        minVoteCount: parsedMinVotes,
      };
    }
    setSaving(true);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.POST("/api/v1/collections", {
        body: {
          name,
          description,
          kind,
          visibility,
          filterConfig,
        },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201 && data) {
        router.push(`/collections/${data.id}`);
        return;
      }
      setFormError(extractError(apiError) ?? "Impossibile creare la collezione.");
    } catch {
      setFormError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">
          Organizzazione
        </p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Collezioni</h1>
        <p className="mt-1.5 text-sm text-muted">
          Ranking manuali con ordine scelto da te oppure filtri salvati che si aggiornano automaticamente.
        </p>
      </header>

      {error ? (
        <div role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
          {error}
        </div>
      ) : null}

      <section aria-labelledby="titolo-nuova-collezione" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
        <h2 id="titolo-nuova-collezione" className="text-lg font-semibold">
          Nuova collezione
        </h2>
        <form onSubmit={(event) => void handleCreate(event)} className="mt-4 space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="sm:col-span-2">
              <label htmlFor="collection-name" className={labelClass}>
                Nome
              </label>
              <input
                id="collection-name"
                type="text"
                maxLength={120}
                value={name}
                onChange={(event) => setName(event.target.value)}
                className={inputClass}
                placeholder="es. Top romance di sempre"
              />
            </div>
            <div>
              <label htmlFor="collection-kind" className={labelClass}>
                Tipo
              </label>
              <select
                id="collection-kind"
                value={kind}
                onChange={(event) => setKind(event.target.value as CollectionKind)}
                className={inputClass}
              >
                <option value="MANUAL">Manuale (ordine scelto da me)</option>
                <option value="DYNAMIC">Dinamica (filtro salvato)</option>
              </select>
            </div>
            <div>
              <label htmlFor="collection-visibility" className={labelClass}>
                Visibilità
              </label>
              <select
                id="collection-visibility"
                value={visibility}
                onChange={(event) => setVisibility(event.target.value as CollectionVisibility)}
                className={inputClass}
              >
                <option value="PRIVATE">Privata</option>
                <option value="FRIENDS">Amici</option>
                <option value="PUBLIC">Pubblica</option>
              </select>
            </div>
            <div className="sm:col-span-2 lg:col-span-4">
              <label htmlFor="collection-description" className={labelClass}>
                Descrizione (opzionale)
              </label>
              <input
                id="collection-description"
                type="text"
                maxLength={5000}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                className={inputClass}
              />
            </div>
          </div>

          {kind === "DYNAMIC" ? (
            <fieldset className="space-y-4 rounded-xl border border-border bg-background/40 p-4">
              <legend className="px-1 text-sm font-semibold">Filtri della collezione dinamica</legend>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <label htmlFor="collection-source" className={labelClass}>
                    Sorgente
                  </label>
                  <select
                    id="collection-source"
                    value={source}
                    onChange={(event) => setSource(event.target.value as SourceValue)}
                    className={inputClass}
                  >
                    <option value="personal">Personale (miei voti)</option>
                    <option value="criterion">Criterio secondario</option>
                    <option value="difference">Sopra/sotto community (differenza)</option>
                    <option value="hidden-gems">Hidden gems (voto alto, bassa popolarità)</option>
                    <option value="friends">Amici (media dei voti visibili)</option>
                    <option value="community">Community interna (voti con consenso)</option>
                    <option value="external">Esterna (snapshot nel catalogo)</option>
                  </select>
                </div>
                {source === "difference" ? (
                  <div>
                    <label htmlFor="collection-difference-sign" className={labelClass}>
                      Filtro differenza
                    </label>
                    <select
                      id="collection-difference-sign"
                      value={differenceSign}
                      onChange={(event) =>
                        setDifferenceSign(event.target.value as DifferenceSign)
                      }
                      className={inputClass}
                    >
                      <option value="all">Tutte le differenze</option>
                      <option value="above">Sopra community</option>
                      <option value="below">Sotto community</option>
                      <option value="equal">In parità</option>
                    </select>
                  </div>
                ) : null}
                {source === "hidden-gems" ? (
                  <>
                    <div>
                      <label htmlFor="collection-min-score" className={labelClass}>
                        Voto esterno minimo
                      </label>
                      <input
                        id="collection-min-score"
                        type="number"
                        min={0}
                        max={10}
                        step={0.1}
                        placeholder="default 8.0"
                        value={minExternalScore}
                        onChange={(event) => setMinExternalScore(event.target.value)}
                        className={inputClass}
                      />
                    </div>
                    <div>
                      <label htmlFor="collection-max-popularity" className={labelClass}>
                        Popolarità massima
                      </label>
                      <input
                        id="collection-max-popularity"
                        type="number"
                        min={0}
                        step={1}
                        placeholder="default 5000"
                        value={maxPopularity}
                        onChange={(event) => setMaxPopularity(event.target.value)}
                        className={inputClass}
                      />
                    </div>
                    <div>
                      <label htmlFor="collection-min-votes" className={labelClass}>
                        Voti minimi
                      </label>
                      <input
                        id="collection-min-votes"
                        type="number"
                        min={0}
                        step={1}
                        placeholder="default 100"
                        value={minVoteCount}
                        onChange={(event) => setMinVoteCount(event.target.value)}
                        className={inputClass}
                      />
                    </div>
                  </>
                ) : null}
                {source === "criterion" ? (
                  <div>
                    <label htmlFor="collection-criterion" className={labelClass}>
                      Criterio secondario
                    </label>
                    <select
                      id="collection-criterion"
                      value={criterion}
                      onChange={(event) => setCriterion(event.target.value)}
                      className={inputClass}
                    >
                      <option value="">Seleziona…</option>
                      {criteria.map((item) => (
                        <option key={item.key} value={item.key}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
                {["external", "difference", "hidden-gems"].includes(source) ? (
                  <div>
                    <label htmlFor="collection-provider" className={labelClass}>
                      Provider esterno (opzionale)
                    </label>
                    <input
                      id="collection-provider"
                      type="text"
                      maxLength={50}
                      value={provider}
                      onChange={(event) => setProvider(event.target.value)}
                      className={inputClass}
                    />
                  </div>
                ) : null}
                <div>
                  <label htmlFor="collection-genre-mode" className={labelClass}>
                    Combinazione generi
                  </label>
                  <select
                    id="collection-genre-mode"
                    value={genreMode}
                    onChange={(event) => setGenreMode(event.target.value as "all" | "any")}
                    className={inputClass}
                  >
                    <option value="all">Tutti (AND)</option>
                    <option value="any">Almeno uno (OR)</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="collection-status" className={labelClass}>
                    Stato personale
                  </label>
                  <select
                    id="collection-status"
                    value={status}
                    onChange={(event) => setStatus(event.target.value)}
                    className={inputClass}
                  >
                    <option value="">Qualsiasi stato</option>
                    <option value="PLANNING">Da guardare</option>
                    <option value="WATCHING">In visione</option>
                    <option value="COMPLETED">Completato</option>
                    <option value="PAUSED">In pausa</option>
                    <option value="DROPPED">Abbandonato</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="collection-favorite" className={labelClass}>
                    Preferiti
                  </label>
                  <select
                    id="collection-favorite"
                    value={favorite}
                    onChange={(event) => setFavorite(event.target.value)}
                    className={inputClass}
                  >
                    <option value="">Tutti</option>
                    <option value="true">Solo preferiti</option>
                    <option value="false">Solo non preferiti</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="collection-year-from" className={labelClass}>
                    Anno da
                  </label>
                  <input
                    id="collection-year-from"
                    type="number"
                    min={1900}
                    max={2100}
                    value={yearFrom}
                    onChange={(event) => setYearFrom(event.target.value)}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="collection-year-to" className={labelClass}>
                    Anno a
                  </label>
                  <input
                    id="collection-year-to"
                    type="number"
                    min={1900}
                    max={2100}
                    value={yearTo}
                    onChange={(event) => setYearTo(event.target.value)}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label htmlFor="collection-format" className={labelClass}>
                    Formato
                  </label>
                  <select
                    id="collection-format"
                    value={animeFormat}
                    onChange={(event) => setAnimeFormat(event.target.value)}
                    className={inputClass}
                  >
                    <option value="">Qualsiasi</option>
                    <option value="TV">TV</option>
                    <option value="MOVIE">Film</option>
                    <option value="OVA">OVA</option>
                    <option value="ONA">ONA</option>
                    <option value="SPECIAL">Special</option>
                    <option value="OTHER">Altro</option>
                    <option value="UNKNOWN">Sconosciuto</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="collection-tag-mode" className={labelClass}>
                    Combinazione tag
                  </label>
                  <select
                    id="collection-tag-mode"
                    value={tagMode}
                    onChange={(event) => setTagMode(event.target.value as "all" | "any")}
                    className={inputClass}
                  >
                    <option value="all">Tutti (AND)</option>
                    <option value="any">Almeno uno (OR)</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="collection-spoiler-tags" className={labelClass}>
                    Tag spoiler
                  </label>
                  <select
                    id="collection-spoiler-tags"
                    value={spoilerTags}
                    onChange={(event) =>
                      setSpoilerTags(event.target.value as "include" | "exclude" | "only")
                    }
                    className={inputClass}
                  >
                    <option value="include">Includi</option>
                    <option value="exclude">Escludi</option>
                    <option value="only">Solo spoiler</option>
                  </select>
                </div>
              </div>
              <fieldset>
                <legend className={labelClass}>Generi</legend>
                <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-background/40 p-3">
                  {genres.map((genre) => {
                    const checked = genreIds.includes(genre.slug);
                    return (
                      <label
                        key={genre.slug}
                        className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${
                          checked
                            ? "border-accent bg-accent/15 text-accent-strong"
                            : "border-border text-muted hover:text-foreground"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(event) =>
                            setGenreIds((previous) =>
                              event.target.checked
                                ? [...new Set([...previous, genre.slug])]
                                : previous.filter((slug) => slug !== genre.slug),
                            )
                          }
                          className="h-4 w-4 accent-[var(--accent)]"
                        />
                        {genre.displayName}
                      </label>
                    );
                  })}
                </div>
              </fieldset>
              {tags.length > 0 ? (
                <fieldset>
                  <legend className={labelClass}>Tag personali</legend>
                  <div className="flex flex-wrap gap-2 rounded-xl border border-border bg-background/40 p-3">
                    {tags.map((tag) => {
                      const checked = tagIds.includes(tag.id);
                      return (
                        <label
                          key={tag.id}
                          className={`inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm ${
                            checked
                              ? "border-accent bg-accent/15 text-accent-strong"
                              : "border-border text-muted hover:text-foreground"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(event) =>
                              setTagIds((previous) =>
                                event.target.checked
                                  ? [...new Set([...previous, tag.id])]
                                  : previous.filter((item) => item !== tag.id),
                              )
                            }
                            className="h-4 w-4 accent-[var(--accent)]"
                          />
                          {tag.name}
                          {tag.spoiler ? " · Spoiler" : ""}
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              ) : null}
            </fieldset>
          ) : null}

          {formError ? (
            <p role="alert" className="rounded-lg border border-red-400/40 bg-red-950/40 px-3 py-2 text-sm text-red-100">
              {formError}
            </p>
          ) : null}
          <Button type="submit" disabled={saving}>
            {saving ? "Creazione…" : "Crea collezione"}
          </Button>
        </form>
      </section>

      <section aria-labelledby="titolo-le-mie-collezioni" className="space-y-3">
        <h2 id="titolo-le-mie-collezioni" className="text-lg font-semibold">
          Le tue collezioni
        </h2>
        {loading ? (
          <div className="space-y-3" aria-busy="true">
            <div className="h-24 animate-pulse rounded-2xl border border-border bg-surface" />
            <p role="status" className="text-sm text-muted">
              Caricamento delle collezioni…
            </p>
          </div>
        ) : collections.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-border bg-surface p-6">
            <p className="font-medium">Non hai ancora collezioni.</p>
            <p className="mt-1 text-sm text-muted">
              Crea un ranking manuale o salva un filtro dinamico dal modulo qui sopra.
            </p>
          </div>
        ) : (
          <ul className="space-y-3">
            {collections.map((collection) => (
              <li key={collection.id}>
                <article className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/collections/${collection.id}`}
                        className="text-lg font-semibold hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                      >
                        {collection.name}
                      </Link>
                      <span className="rounded-full border border-border px-2.5 py-0.5 text-xs text-muted">
                        {collection.kind === "MANUAL" ? "Manuale" : "Dinamica"}
                      </span>
                      <span className="rounded-full border border-border px-2.5 py-0.5 text-xs text-muted">
                        {collection.visibility === "PRIVATE"
                          ? "Privata"
                          : collection.visibility === "FRIENDS"
                            ? "Amici"
                            : "Pubblica"}
                      </span>
                    </div>
                    {collection.description ? (
                      <p className="mt-1 text-sm text-muted">{collection.description}</p>
                    ) : null}
                    <p className="mt-1 text-xs text-muted">
                      {collection.kind === "MANUAL"
                        ? `${collection.itemCount} elementi · posizione manuale`
                        : `Filtro salvato · versione ${collection.version}`}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-2">
                    <Link
                      href={`/collections/${collection.id}`}
                      className="inline-flex h-9 items-center rounded-lg border border-border bg-surface-strong px-3 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      Apri
                    </Link>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void handleDelete(collection.id)}
                    >
                      Elimina
                    </Button>
                  </div>
                </article>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
