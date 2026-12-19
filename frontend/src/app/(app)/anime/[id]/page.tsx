"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type AnimeDetail = components["schemas"]["AnimeDetail"];
type TrackingOut = components["schemas"]["TrackingOut"];
type LibraryUpdateRequest = components["schemas"]["LibraryUpdateRequest"];
type SecondaryRatingsOut = components["schemas"]["SecondaryRatingsOut"];
type TagOut = components["schemas"]["TagOut"];
type ReviewOut = components["schemas"]["ReviewOut"];
type ReviewVisibility = "PRIVATE" | "FRIENDS" | "PUBLIC";
type WatchCyclesOut = components["schemas"]["WatchCyclesOut"];
type FriendRatingsOut = components["schemas"]["FriendRatingsOut"];
type CommunityRatingOut = components["schemas"]["CommunityRatingOut"];
type AnimeStatus = components["schemas"]["Status"];
type Priority = components["schemas"]["Priority"];

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

const STATUS_OPTIONS: Array<{ value: AnimeStatus; label: string }> = [
  { value: "PLANNING", label: "Da guardare" },
  { value: "WATCHING", label: "In visione" },
  { value: "COMPLETED", label: "Completato" },
  { value: "PAUSED", label: "In pausa" },
  { value: "DROPPED", label: "Abbandonato" },
];

const PRIORITY_OPTIONS: Array<{ value: Priority; label: string }> = [
  { value: "LOW", label: "Bassa" },
  { value: "NORMAL", label: "Normale" },
  { value: "HIGH", label: "Alta" },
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

const RELEASE_STATUS_LABELS: Record<string, string> = {
  AIRING: "In corso",
  FINISHED: "Concluso",
  ANNOUNCED: "Annunciato",
  OTHER: "Altro",
  UNKNOWN: "Sconosciuto",
};

function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString("it-IT", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("it-IT");
}

function extractErrorMessage(error: unknown): string | null {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return null;
}

export default function AnimeDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const animeId = Number(params.id);
  const validId = Number.isInteger(animeId) && animeId > 0;

  const [anime, setAnime] = useState<AnimeDetail | null>(null);
  const [entry, setEntry] = useState<TrackingOut | null>(null);
  const [secondaryRatings, setSecondaryRatings] = useState<SecondaryRatingsOut | null>(null);
  const [secondaryDrafts, setSecondaryDrafts] = useState<Record<string, string>>({});
  const [allTags, setAllTags] = useState<TagOut[]>([]);
  const [entryTagIds, setEntryTagIds] = useState<number[]>([]);
  const [newTagName, setNewTagName] = useState("");
  const [newTagColor, setNewTagColor] = useState("");
  const [newTagSpoiler, setNewTagSpoiler] = useState(false);
  const [review, setReview] = useState<ReviewOut | null>(null);
  const [reviewBody, setReviewBody] = useState("");
  const [reviewSpoiler, setReviewSpoiler] = useState(false);
  const [reviewVisibility, setReviewVisibility] = useState<ReviewVisibility>("PRIVATE");
  const [watchCycles, setWatchCycles] = useState<WatchCyclesOut | null>(null);
  const [confirmRewatch, setConfirmRewatch] = useState(false);
  const [friendRatings, setFriendRatings] = useState<FriendRatingsOut | null>(null);
  const [communityRating, setCommunityRating] = useState<CommunityRatingOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const [voteDraft, setVoteDraft] = useState("");
  const [noteDraft, setNoteDraft] = useState("");
  const [startedDraft, setStartedDraft] = useState("");
  const [completedDraft, setCompletedDraft] = useState("");
  const [progressDraft, setProgressDraft] = useState("");

  function applyDrafts(next: TrackingOut | null) {
    setVoteDraft(next?.score === null || next?.score === undefined ? "" : String(next.score));
    setNoteDraft(next?.privateNote ?? "");
    setStartedDraft(next?.startedOn ?? "");
    setCompletedDraft(next?.completedOn ?? "");
    setProgressDraft(next ? String(next.progress) : "");
  }

  function applyEntry(next: TrackingOut | null) {
    setEntry(next);
    applyDrafts(next);
    setConfirmDelete(false);
  }

  function applyReview(next: ReviewOut | null) {
    setReview(next);
    setReviewBody(next?.body ?? "");
    setReviewSpoiler(next?.spoiler ?? false);
    setReviewVisibility((next?.visibility as ReviewVisibility) ?? "PRIVATE");
  }

  function applySecondary(next: SecondaryRatingsOut | null) {
    setSecondaryRatings(next);
    const drafts: Record<string, string> = {};
    for (const item of next?.items ?? []) {
      drafts[item.criterionKey] =
        item.score === null || item.score === undefined ? "" : String(item.score);
    }
    setSecondaryDrafts(drafts);
  }

  async function refreshSecondaryRatings() {
    const result = await api.GET("/api/v1/library/{anime_id}/secondary-ratings", {
      params: { path: { anime_id: animeId } },
    });
    if (result.response.status === 200 && result.data) {
      applySecondary(result.data);
    }
  }

  async function refreshWatchCycles() {
    const result = await api.GET("/api/v1/library/{anime_id}/cycles", {
      params: { path: { anime_id: animeId } },
    });
    if (result.response.status === 200 && result.data) {
      setWatchCycles(result.data);
    } else if (result.response.status === 404) {
      setWatchCycles(null);
      setConfirmRewatch(false);
    }
  }

  useEffect(() => {
    if (!validId) return;
    let active = true;
    Promise.all([
      api.GET("/api/v1/anime/{anime_id}", { params: { path: { anime_id: animeId } } }),
      api.GET("/api/v1/library/{anime_id}", { params: { path: { anime_id: animeId } } }),
      api.GET("/api/v1/library/{anime_id}/secondary-ratings", {
        params: { path: { anime_id: animeId } },
      }),
      api.GET("/api/v1/tags"),
      api.GET("/api/v1/library/{anime_id}/tags", { params: { path: { anime_id: animeId } } }),
      api.GET("/api/v1/library/{anime_id}/review", { params: { path: { anime_id: animeId } } }),
      api.GET("/api/v1/library/{anime_id}/cycles", { params: { path: { anime_id: animeId } } }),
      api.GET("/api/v1/anime/{anime_id}/friends-ratings", {
        params: { path: { anime_id: animeId } },
      }),
      api.GET("/api/v1/anime/{anime_id}/community-rating", {
        params: { path: { anime_id: animeId } },
      }),
    ])
      .then(
        ([
          animeResult,
          libraryResult,
          secondaryResult,
          tagsResult,
          entryTagsResult,
          reviewResult,
          cyclesResult,
          friendRatingsResult,
          communityRatingResult,
        ]) => {
        if (!active) return;
        setFriendRatings(
          friendRatingsResult.response.status === 200 && friendRatingsResult.data
            ? friendRatingsResult.data
            : null,
        );
        setCommunityRating(
          communityRatingResult.response.status === 200 && communityRatingResult.data
            ? communityRatingResult.data
            : null,
        );
        applyReview(reviewResult.response.status === 200 && reviewResult.data ? reviewResult.data : null);
        setWatchCycles(
          cyclesResult.response.status === 200 && cyclesResult.data ? cyclesResult.data : null,
        );
        if (tagsResult.response.status === 200 && tagsResult.data) {
          setAllTags(tagsResult.data);
        }
        if (entryTagsResult.response.status === 200 && entryTagsResult.data) {
          setEntryTagIds(entryTagsResult.data.map((tag) => tag.id));
        } else {
          setEntryTagIds([]);
        }
        if (
          animeResult.response.status === 401 ||
          libraryResult.response.status === 401
        ) {
          router.replace("/login");
          return;
        }
        if (animeResult.response.status === 404) {
          setNotFound(true);
          setLoading(false);
          return;
        }
        if (animeResult.response.status !== 200 || !animeResult.data) {
          setLoadError("Impossibile caricare la scheda anime. Riprova.");
          setLoading(false);
          return;
        }
        setAnime(animeResult.data);
        const libraryEntry =
          libraryResult.response.status === 200 && libraryResult.data
            ? libraryResult.data
            : null;
        setEntry(libraryEntry);
        applyDrafts(libraryEntry);
        applySecondary(
          secondaryResult.response.status === 200 && secondaryResult.data
            ? secondaryResult.data
            : null,
        );
        setNotFound(false);
        setLoadError(null);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setLoadError("Impossibile contattare il server. Riprova.");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [animeId, reloadKey, router, validId]);

  function mapFailure(status: number, apiError: unknown, fallback: string): string {
    if (status === 409) {
      return "Il titolo è stato aggiornato in un'altra scheda: ricarica la pagina per applicare le modifiche.";
    }
    if (status === 429) return "Troppe richieste: attendi qualche secondo e riprova.";
    if (status === 403) return "Permesso negato.";
    if (status === 400) return extractErrorMessage(apiError) ?? fallback;
    if (status === 422) return "Controlla i dati inseriti e riprova.";
    return fallback;
  }

  async function handleAddToLibrary() {
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.PUT("/api/v1/library/{anime_id}", {
        params: { path: { anime_id: animeId } },
        body: {
          status: "PLANNING",
          progress: 0,
          favorite: false,
          priority: "NORMAL",
          privateNote: "",
        },
        headers: { "X-CSRFToken": csrfToken },
      });
      if ((response.status === 200 || response.status === 201) && data) {
        applyEntry(data);
        await refreshSecondaryRatings();
        await refreshWatchCycles();
        setNotice("Aggiunto alla watchlist come «Da guardare».");
        return;
      }
      setActionError(mapFailure(response.status, error, "Impossibile aggiungere il titolo alla libreria."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handlePatch(
    updates: Omit<LibraryUpdateRequest, "version">,
    successMessage: string,
  ) {
    if (!entry) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.PATCH("/api/v1/library/{anime_id}", {
        params: { path: { anime_id: animeId } },
        body: { ...updates, version: entry.version },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 200 && data) {
        applyEntry(data);
        await refreshWatchCycles();
        setNotice(successMessage);
        return;
      }
      setActionError(mapFailure(response.status, error, "Operazione non riuscita."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleIncrementProgress() {
    if (!entry) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.POST(
        "/api/v1/library/{anime_id}/progress",
        {
          params: { path: { anime_id: animeId } },
          headers: {
            "X-CSRFToken": csrfToken,
            "Idempotency-Key": crypto.randomUUID(),
          },
        },
      );
      if (response.status === 200 && data) {
        applyEntry(data);
        await refreshWatchCycles();
        setNotice("Progresso aggiornato.");
        return;
      }
      setActionError(mapFailure(response.status, error, "Impossibile aggiornare il progresso."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  function handleSaveVote() {
    const raw = voteDraft.trim();
    if (!raw) {
      setActionError("Inserisci un voto tra 1 e 10 (es. 8,5) oppure usa «Rimuovi voto».");
      return;
    }
    if (!/^(10([.,]0+)?|[1-9]([.,][0-9])?)$/.test(raw)) {
      setActionError("Voto non valido: usa un numero tra 1 e 10 con al massimo una cifra decimale (es. 8,5).");
      return;
    }
    void handlePatch({ score: raw.replace(",", ".") }, "Voto personale salvato.");
  }

  function handleSaveProgress() {
    const raw = progressDraft.trim();
    const value = Number(raw);
    if (!/^\d+$/.test(raw) || !Number.isInteger(value) || value < 0) {
      setActionError("Il progresso deve essere un numero intero non negativo.");
      return;
    }
    if (anime?.episodeCount != null && value > anime.episodeCount) {
      setActionError(`Il progresso non può superare il totale noto di ${anime.episodeCount} episodi.`);
      return;
    }
    void handlePatch({ progress: value }, "Progresso aggiornato.");
  }

  async function handleDelete() {
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response } = await api.DELETE("/api/v1/library/{anime_id}", {
        params: { path: { anime_id: animeId } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204 || response.status === 404) {
        applyEntry(null);
        applySecondary(null);
        applyReview(null);
        setWatchCycles(null);
        setConfirmRewatch(false);
        setEntryTagIds([]);
        setConfirmDelete(false);
        setNotice("Rimosso dalla libreria.");
        return;
      }
      setActionError("Impossibile rimuovere il titolo dalla libreria.");
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  function mapTagFailure(status: number, apiError: unknown, fallback: string): string {
    if (status === 400) return extractErrorMessage(apiError) ?? fallback;
    if (status === 422) return "Controlla i dati del tag e riprova.";
    if (status === 429) return "Troppe richieste: attendi qualche secondo e riprova.";
    return fallback;
  }

  async function handleSaveTags(nextIds: number[], successMessage: string) {
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.PUT("/api/v1/library/{anime_id}/tags", {
        params: { path: { anime_id: animeId } },
        body: { tagIds: nextIds },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 200 && data) {
        setEntryTagIds(data.map((tag) => tag.id));
        setNotice(successMessage);
        return;
      }
      setActionError(mapTagFailure(response.status, error, "Impossibile salvare i tag."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleCreateTag() {
    const name = newTagName.trim();
    if (!name) {
      setActionError("Inserisci il nome del nuovo tag.");
      return;
    }
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.POST("/api/v1/tags", {
        body: { name, color: newTagColor.trim(), spoiler: newTagSpoiler },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201 && data) {
        setAllTags((previous) => [...previous, data].sort((a, b) => a.name.localeCompare(b.name)));
        setNewTagName("");
        setNewTagColor("");
        setNewTagSpoiler(false);
        await handleSaveTags([...entryTagIds, data.id], "Tag creato e assegnato.");
        return;
      }
      setActionError(mapTagFailure(response.status, error, "Impossibile creare il tag."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteTag(tagId: number) {
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response } = await api.DELETE("/api/v1/tags/{tag_id}", {
        params: { path: { tag_id: tagId } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204 || response.status === 404) {
        setAllTags((previous) => previous.filter((tag) => tag.id !== tagId));
        setEntryTagIds((previous) => previous.filter((id) => id !== tagId));
        setNotice("Tag eliminato (gli anime restano in libreria).");
        return;
      }
      setActionError("Impossibile eliminare il tag.");
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleStartRewatch() {
    if (!entry) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.POST("/api/v1/library/{anime_id}/cycles", {
        params: { path: { anime_id: animeId } },
        body: { version: entry.version },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 200 && data) {
        setWatchCycles(data);
        applyEntry(data.entry);
        setConfirmRewatch(false);
        setNotice("Rewatch iniziato: nuovo ciclo da 0, lo storico resta disponibile.");
        return;
      }
      setActionError(mapFailure(response.status, error, "Impossibile iniziare il rewatch."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveReview() {
    if (!reviewBody.trim()) {
      setActionError("Il testo della recensione è obbligatorio.");
      return;
    }
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error } = await api.PUT("/api/v1/library/{anime_id}/review", {
        params: { path: { anime_id: animeId } },
        body: {
          body: reviewBody,
          spoiler: reviewSpoiler,
          visibility: reviewVisibility,
        },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 200 && data) {
        applyReview(data);
        setNotice("Recensione salvata.");
        return;
      }
      setActionError(mapFailure(response.status, error, "Impossibile salvare la recensione."));
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteReview() {
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response } = await api.DELETE("/api/v1/library/{anime_id}/review", {
        params: { path: { anime_id: animeId } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204 || response.status === 404) {
        applyReview(null);
        setNotice("Recensione eliminata.");
        return;
      }
      setActionError("Impossibile eliminare la recensione.");
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveSecondary() {
    if (!secondaryRatings) return;
    setSaving(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const scores: Record<string, string | null> = {};
      for (const item of secondaryRatings.items) {
        if (!item.applicable) continue;
        const raw = (secondaryDrafts[item.criterionKey] ?? "").trim();
        scores[item.criterionKey] = raw ? raw.replace(",", ".") : null;
      }
      const { data, response, error } = await api.PUT(
        "/api/v1/library/{anime_id}/secondary-ratings",
        {
          params: { path: { anime_id: animeId } },
          body: { scores },
          headers: { "X-CSRFToken": csrfToken },
        },
      );
      if (response.status === 200 && data) {
        applySecondary(data);
        setNotice("Valutazioni secondarie salvate.");
        return;
      }
      setActionError(
        mapFailure(response.status, error, "Impossibile salvare le valutazioni secondarie."),
      );
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSaving(false);
    }
  }

  if (!validId || notFound) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-xl font-semibold">Anime non trovato</h1>
        <p className="mt-2 text-sm text-muted">Il titolo richiesto non esiste nel catalogo locale.</p>
        <Link href="/explore" className="mt-4 inline-block text-sm text-accent-strong underline-offset-4 hover:underline">
          Torna a Esplora
        </Link>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-64 animate-pulse rounded-lg bg-surface" />
        <div className="h-40 animate-pulse rounded-2xl border border-border bg-surface" />
        <div className="h-64 animate-pulse rounded-2xl border border-border bg-surface" />
        <p role="status" className="text-sm text-muted">
          Caricamento della scheda anime…
        </p>
      </div>
    );
  }

  if (loadError || !anime) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Scheda non disponibile</h1>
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

  const totalEpisodes = anime.episodeCount;
  const progressPercent =
    totalEpisodes && totalEpisodes > 0 && entry
      ? Math.min(100, Math.round((entry.progress / totalEpisodes) * 100))
      : null;
  const externalRating = anime.externalRating ?? null;
  const metaItems = [
    FORMAT_LABELS[anime.format] ?? anime.format,
    RELEASE_STATUS_LABELS[anime.releaseStatus] ?? anime.releaseStatus,
    anime.startDate ? `Inizio ${anime.startDate}` : null,
    anime.endDate ? `Fine ${anime.endDate}` : null,
    totalEpisodes ? `${totalEpisodes} episodi` : null,
    anime.durationMinutes ? `${anime.durationMinutes} min per episodio` : null,
  ].filter(Boolean);

  return (
    <div className="space-y-6">
      <Link
        href="/explore"
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
      >
        ← Torna a Esplora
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
            <h1 className="text-balance text-3xl font-semibold tracking-tight">{anime.titleDisplay}</h1>
            {anime.titleOriginal ? <p className="mt-1 text-base text-muted">{anime.titleOriginal}</p> : null}
          </div>
          <span className="shrink-0 rounded-full border border-border bg-background/50 px-3 py-1 text-xs text-muted">
            {anime.origin === "MANUAL" ? "Catalogo locale" : "Provider esterno"}
          </span>
        </div>

        <p className="mt-3 text-sm text-muted">{metaItems.join(" · ")}</p>

        {anime.genres.length > 0 ? (
          <ul className="mt-4 flex flex-wrap gap-2" aria-label="Generi">
            {anime.genres.map((genre) => (
              <li key={genre.slug} className="rounded-full border border-border bg-background/50 px-3 py-1 text-xs text-muted">
                {genre.displayName}
              </li>
            ))}
          </ul>
        ) : null}

        <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">Sinossi</h2>
            <p className="mt-2 whitespace-pre-line text-sm leading-7 text-foreground/90">
              {anime.synopsis || "Sinossi non disponibile."}
            </p>
            {anime.titles.length > 1 ? (
              <div className="mt-4">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-muted">Titoli registrati</h3>
                <ul className="mt-2 space-y-1 text-sm text-muted">
                  {anime.titles.map((title, index) => (
                    <li key={`${title.kind}-${title.title}-${index}`}>
                      <span className="text-foreground/80">{title.title}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>

          <aside aria-labelledby="titolo-voto-esterno" className="rounded-xl border border-border bg-background/40 p-4">
            <h2 id="titolo-voto-esterno" className="text-sm font-semibold uppercase tracking-wide text-muted">
              Voto community esterna
            </h2>
            {externalRating ? (
              <div className="mt-3 space-y-1.5">
                <p className="text-3xl font-semibold tabular-nums text-accent-strong">
                  {formatScore(externalRating.score)}
                  <span className="ml-1 text-sm font-normal text-muted">/ 10</span>
                </p>
                <p className="text-sm text-muted">
                  Fonte: {externalRating.provider}
                  {externalRating.voteCount != null
                    ? ` · ${externalRating.voteCount.toLocaleString("it-IT")} voti`
                    : ""}
                </p>
                <p className="text-xs text-muted">Aggiornato: {formatDate(externalRating.fetchedAt)}</p>
                {externalRating.sourceUrl ? (
                  <a
                    href={externalRating.sourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-block text-sm text-accent-strong underline-offset-4 hover:underline"
                  >
                    Vedi la fonte
                  </a>
                ) : null}
              </div>
            ) : (
              <p className="mt-3 text-sm text-muted">Non disponibile dalla fonte.</p>
            )}

            <div className="mt-4 border-t border-border pt-4">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-muted">
                Voti degli amici
              </h3>
              {friendRatings && friendRatings.items.length > 0 ? (
                <ul className="mt-2 space-y-1.5 text-sm">
                  {friendRatings.items.map((item) => (
                    <li key={item.username} className="flex items-center justify-between gap-2">
                      <span className="truncate">{item.displayName}</span>
                      <span className="font-semibold tabular-nums text-accent-strong">
                        {formatScore(item.score)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm text-muted">
                  Nessun voto visibile di amici per questo titolo.
                </p>
              )}

              <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-muted">
                Community interna
              </h3>
              {communityRating ? (
                communityRating.enabled ? (
                  communityRating.sufficient ? (
                    <div className="mt-2 space-y-1">
                      <p className="text-2xl font-semibold tabular-nums text-accent-strong">
                        {formatScore(communityRating.averageScore)}
                        <span className="ml-1 text-sm font-normal text-muted">/ 10</span>
                      </p>
                      <p className="text-xs text-muted">
                        Media di {communityRating.eligibleCount} contribuenti con consenso aggregato.
                      </p>
                    </div>
                  ) : (
                    <p className="mt-2 text-sm text-muted">
                      Dati insufficienti: servono almeno {communityRating.threshold} contribuenti con consenso aggregato.
                    </p>
                  )
                ) : (
                  <p className="mt-2 text-sm text-muted">Community interna non attiva.</p>
                )
              ) : null}
            </div>
          </aside>
        </div>
      </header>

      <section aria-labelledby="titolo-libreria" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="titolo-libreria" className="text-lg font-semibold">
              La tua libreria
            </h2>
            <p className="mt-1 text-sm text-muted">
              Stato, progresso, voto personale, preferiti e note sono privati e appartengono solo al tuo account.
            </p>
          </div>
          {entry ? (
            <span className="rounded-full border border-border px-2.5 py-1 text-xs text-muted">
              Versione {entry.version}
            </span>
          ) : null}
        </div>

        {!entry ? (
          <div className="mt-5 rounded-xl border border-dashed border-border bg-background/40 p-5">
            <p className="text-sm text-muted">Questo anime non è ancora nella tua libreria.</p>
            <Button className="mt-4" onClick={() => void handleAddToLibrary()} disabled={saving}>
              {saving ? "Aggiunta…" : "Aggiungi alla watchlist"}
            </Button>
          </div>
        ) : (
          <div className="mt-5 grid gap-6 lg:grid-cols-2">
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="library-status" className={labelClass}>
                    Stato di visione
                  </label>
                  <select
                    id="library-status"
                    value={entry.status}
                    disabled={saving}
                    onChange={(event) =>
                      void handlePatch({ status: event.target.value as AnimeStatus }, "Stato aggiornato.")
                    }
                    className={inputClass}
                  >
                    {STATUS_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="library-priority" className={labelClass}>
                    Priorità watchlist
                  </label>
                  <select
                    id="library-priority"
                    value={entry.priority}
                    disabled={saving}
                    onChange={(event) =>
                      void handlePatch(
                        { priority: event.target.value as Priority },
                        "Priorità aggiornata.",
                      )
                    }
                    className={inputClass}
                  >
                    {PRIORITY_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-background/40 p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-medium">Progresso episodi</p>
                    <p className="mt-0.5 text-2xl font-semibold tabular-nums">
                      {entry.progress}
                      <span className="text-base font-normal text-muted">/{totalEpisodes ?? "?"}</span>
                    </p>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleIncrementProgress()}
                    disabled={saving || (totalEpisodes != null && entry.progress >= totalEpisodes)}
                  >
                    +1 episodio
                  </Button>
                </div>
                {progressPercent !== null ? (
                  <div
                    role="progressbar"
                    aria-label="Progresso episodi"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={progressPercent}
                    className="mt-3 h-2 w-full overflow-hidden rounded-full bg-border"
                  >
                    <div className="h-full rounded-full bg-success" style={{ width: `${progressPercent}%` }} />
                  </div>
                ) : null}
                <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <label htmlFor="library-progress" className={labelClass}>
                      Imposta progresso manualmente
                    </label>
                    <input
                      id="library-progress"
                      type="number"
                      min={0}
                      max={totalEpisodes ?? undefined}
                      step={1}
                      value={progressDraft}
                      onChange={(event) => setProgressDraft(event.target.value)}
                      className={inputClass}
                    />
                  </div>
                  <Button variant="secondary" onClick={handleSaveProgress} disabled={saving}>
                    Salva progresso
                  </Button>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-background/40 p-4">
                <p className="text-sm font-medium">Preferito</p>
                <p className="mt-1 text-sm text-muted">
                  {entry.favorite
                    ? "Questo titolo è tra i tuoi preferiti."
                    : "Non è ancora tra i tuoi preferiti."}
                </p>
                <Button
                  className="mt-3"
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    void handlePatch(
                      { favorite: !entry.favorite },
                      entry.favorite ? "Rimosso dai preferiti." : "Aggiunto ai preferiti.",
                    )
                  }
                  disabled={saving}
                >
                  {entry.favorite ? "Rimuovi dai preferiti" : "Aggiungi ai preferiti"}
                </Button>
              </div>
            </div>

            <div className="space-y-5">
              <div className="rounded-xl border border-border bg-background/40 p-4">
                <label htmlFor="library-vote" className={labelClass}>
                  Voto personale (1–10, facoltativo)
                </label>
                <p className="mb-2 text-sm text-muted" id="library-vote-help">
                  {entry.score === null
                    ? "Non valutato"
                    : `Voto attuale: ${formatScore(entry.score)}`}
                </p>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    id="library-vote"
                    type="text"
                    inputMode="decimal"
                    placeholder="es. 8,5"
                    aria-describedby="library-vote-help"
                    value={voteDraft}
                    onChange={(event) => setVoteDraft(event.target.value)}
                    className={inputClass}
                  />
                  <Button variant="secondary" onClick={handleSaveVote} disabled={saving}>
                    Salva voto
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => void handlePatch({ score: null }, "Voto rimosso.")}
                    disabled={saving || entry.score === null}
                  >
                    Rimuovi voto
                  </Button>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-background/40 p-4">
                <label htmlFor="library-note" className={labelClass}>
                  Nota privata
                </label>
                <textarea
                  id="library-note"
                  rows={4}
                  maxLength={5000}
                  value={noteDraft}
                  onChange={(event) => setNoteDraft(event.target.value)}
                  className={inputClass}
                  placeholder="Le tue impressioni, sempre private…"
                />
                <div className="mt-3 flex justify-end">
                  <Button
                    variant="secondary"
                    onClick={() => void handlePatch({ privateNote: noteDraft }, "Nota salvata.")}
                    disabled={saving}
                  >
                    Salva nota
                  </Button>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-background/40 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold">Cicli di visione (rewatch)</h3>
                    <p className="mt-1 text-xs text-muted">
                      Il ciclo corrente è allineato al progresso del record; i cicli precedenti restano nello storico e contribuiscono agli episodi complessivi.
                    </p>
                  </div>
                  {watchCycles ? (
                    <p className="text-xs text-muted" aria-live="polite">
                      {watchCycles.totalEpisodesWatched} episodi in tutti i cicli
                    </p>
                  ) : null}
                </div>
                {watchCycles ? (
                  <ol className="mt-3 space-y-1.5">
                    {watchCycles.cycles.map((cycle) => (
                      <li
                        key={cycle.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-background/50 px-3 py-2 text-sm"
                      >
                        <span>
                          Ciclo {cycle.cycleNumber}
                          <span className="ml-2 rounded-full border border-border px-2 py-0.5 text-[11px] text-muted">
                            {cycle.cycleNumber === watchCycles.currentCycleNumber
                              ? "Ciclo corrente"
                              : "Storico"}
                          </span>
                        </span>
                        <span className="text-muted">
                          {cycle.progress} ep. ·{" "}
                          {cycle.startedOn ? `inizio ${cycle.startedOn}` : "inizio —"} ·{" "}
                          {cycle.completedOn ? `fine ${cycle.completedOn}` : "fine —"}
                        </span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="mt-3 text-sm text-muted">Nessun ciclo registrato per questo titolo.</p>
                )}
                {entry.status === "COMPLETED" ? (
                  !confirmRewatch ? (
                    <div className="mt-3">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setConfirmRewatch(true)}
                        disabled={saving}
                      >
                        Inizia rewatch
                      </Button>
                    </div>
                  ) : (
                    <div className="mt-3 rounded-lg border border-amber-400/40 bg-amber-950/20 p-3">
                      <p className="text-sm text-amber-100">
                        Verrà azzerato il progresso del record corrente e iniziato un nuovo ciclo. Lo storico dei cicli precedenti resta invariato.
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => void handleStartRewatch()}
                          disabled={saving}
                        >
                          {saving ? "Avvio…" : "Confermi: inizia rewatch"}
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setConfirmRewatch(false)}
                          disabled={saving}
                        >
                          Annulla
                        </Button>
                      </div>
                    </div>
                  )
                ) : (
                  <p className="mt-3 text-xs text-muted">
                    Il rewatch si può iniziare quando lo stato è «Completato».
                  </p>
                )}
              </div>

              <div className="rounded-xl border border-border bg-background/40 p-4">
                <label htmlFor="review-body" className={labelClass}>
                  Recensione
                </label>
                <p className="mb-2 text-sm text-muted">
                  Testo separato dalla nota privata. La visibilità selezionata sarà applicata con profili e amicizie; di default resta privata.
                </p>
                <textarea
                  id="review-body"
                  rows={5}
                  maxLength={10000}
                  value={reviewBody}
                  onChange={(event) => setReviewBody(event.target.value)}
                  className={inputClass}
                  placeholder="La tua recensione, modificabile nel tempo…"
                />
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <label className="inline-flex min-h-10 items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={reviewSpoiler}
                      onChange={(event) => setReviewSpoiler(event.target.checked)}
                      className="h-4 w-4 accent-[var(--accent)]"
                    />
                    Contiene spoiler
                  </label>
                  <div>
                    <label htmlFor="review-visibility" className={labelClass}>
                      Visibilità recensione
                    </label>
                    <select
                      id="review-visibility"
                      value={reviewVisibility}
                      onChange={(event) =>
                        setReviewVisibility(event.target.value as ReviewVisibility)
                      }
                      className={inputClass}
                    >
                      <option value="PRIVATE">Privata</option>
                      <option value="FRIENDS">Amici</option>
                      <option value="PUBLIC">Pubblica</option>
                    </select>
                  </div>
                </div>
                {review ? (
                  <p className="mt-2 text-xs text-muted">
                    Recensione salvata{review.spoiler ? " · contiene spoiler" : ""} · visibilità{" "}
                    {review.visibility === "PRIVATE"
                      ? "privata"
                      : review.visibility === "FRIENDS"
                        ? "amici"
                        : "pubblica"}
                    .
                  </p>
                ) : null}
                <div className="mt-3 flex flex-wrap justify-end gap-2">
                  {review ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void handleDeleteReview()}
                      disabled={saving}
                    >
                      Elimina recensione
                    </Button>
                  ) : null}
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleSaveReview()}
                    disabled={saving}
                  >
                    Salva recensione
                  </Button>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-background/40 p-4">
                <p className="text-sm font-medium">Date di visione</p>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <div>
                    <label htmlFor="library-started" className={labelClass}>
                      Inizio
                    </label>
                    <input
                      id="library-started"
                      type="date"
                      value={startedDraft}
                      onChange={(event) => setStartedDraft(event.target.value)}
                      className={inputClass}
                    />
                  </div>
                  <div>
                    <label htmlFor="library-completed" className={labelClass}>
                      Fine
                    </label>
                    <input
                      id="library-completed"
                      type="date"
                      value={completedDraft}
                      onChange={(event) => setCompletedDraft(event.target.value)}
                      className={inputClass}
                    />
                  </div>
                </div>
                <div className="mt-3 flex justify-end">
                  <Button
                    variant="secondary"
                    onClick={() =>
                      void handlePatch(
                        {
                          startedOn: startedDraft || null,
                          completedOn: completedDraft || null,
                        },
                        "Date aggiornate.",
                      )
                    }
                    disabled={saving}
                  >
                    Salva date
                  </Button>
                </div>
              </div>
            </div>
          </div>
        )}

        {entry && secondaryRatings ? (
          <div className="mt-6 rounded-xl border border-border bg-background/40 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold">Valutazioni secondarie</h3>
                <p className="mt-1 text-sm text-muted">
                  Facoltative, stessa scala 1–10 del voto personale. La media dei soli criteri compilati non sostituisce il voto principale.
                </p>
              </div>
              <p className="text-sm text-muted" aria-live="polite">
                {secondaryRatings.averageScore !== null
                  ? `Media criteri: ${formatScore(secondaryRatings.averageScore)} (${secondaryRatings.compiledCount})`
                  : "Nessun criterio compilato"}
              </p>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {secondaryRatings.items.map((item) => {
                const inputId = `secondary-${item.criterionKey}`;
                return (
                  <div key={item.criterionKey}>
                    <label htmlFor={inputId} className={labelClass}>
                      {item.label}
                    </label>
                    {item.applicable ? (
                      <input
                        id={inputId}
                        type="text"
                        inputMode="decimal"
                        placeholder="es. 8,5"
                        value={secondaryDrafts[item.criterionKey] ?? ""}
                        onChange={(event) =>
                          setSecondaryDrafts((previous) => ({
                            ...previous,
                            [item.criterionKey]: event.target.value,
                          }))
                        }
                        className={inputClass}
                      />
                    ) : (
                      <p id={inputId} className="rounded-lg border border-dashed border-border px-3 py-2 text-sm text-muted">
                        Non applicabile a questo titolo.
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-muted">
                Lascia vuoto un campo per rimuovere quel voto. Criterio «Sviluppo della relazione romantica»: solo anime Romance (o con tag pertinente in v0.2).
              </p>
              <Button variant="secondary" onClick={() => void handleSaveSecondary()} disabled={saving}>
                Salva valutazioni secondarie
              </Button>
            </div>
          </div>
        ) : null}

        {entry ? (
          <div className="mt-6 rounded-xl border border-border bg-background/40 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold">Tag personali</h3>
                <p className="mt-1 text-sm text-muted">
                  Tag privati del tuo account; i tag con etichetta Spoiler sono segnalati e filtrabili. Eliminare un tag non rimuove gli anime.
                </p>
              </div>
            </div>
            {allTags.length === 0 ? (
              <p className="mt-3 text-sm text-muted">Nessun tag creato: aggiungine uno dal modulo qui sotto.</p>
            ) : (
              <ul className="mt-4 flex flex-wrap gap-2">
                {allTags.map((tag) => {
                  const checked = entryTagIds.includes(tag.id);
                  return (
                    <li key={tag.id} className="flex items-center gap-1 rounded-full border border-border bg-background/60 pl-3 pr-1">
                      <label className="inline-flex min-h-9 cursor-pointer items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(event) =>
                            setEntryTagIds((previous) =>
                              event.target.checked
                                ? [...new Set([...previous, tag.id])]
                                : previous.filter((id) => id !== tag.id),
                            )
                          }
                          className="h-4 w-4 accent-[var(--accent)]"
                        />
                        {tag.color ? (
                          <span
                            aria-hidden="true"
                            className="h-2.5 w-2.5 rounded-full border border-border"
                            style={{ backgroundColor: tag.color }}
                          />
                        ) : null}
                        <span>{tag.name}</span>
                        {tag.spoiler ? (
                          <span className="rounded-full border border-amber-400/40 bg-amber-950/30 px-1.5 py-0.5 text-[11px] text-amber-100">
                            Spoiler
                          </span>
                        ) : null}
                      </label>
                      <button
                        type="button"
                        aria-label={`Elimina tag ${tag.name}`}
                        onClick={() => void handleDeleteTag(tag.id)}
                        disabled={saving}
                        className="rounded-full px-2 py-1 text-xs text-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                      >
                        ×
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => void handleSaveTags(entryTagIds, "Tag aggiornati.")}
                disabled={saving}
              >
                Salva tag
              </Button>
            </div>
            <div className="mt-4 grid gap-3 border-t border-border pt-4 sm:grid-cols-[minmax(0,1fr)_140px_auto_auto] sm:items-end">
              <div>
                <label htmlFor="new-tag-name" className={labelClass}>
                  Nuovo tag
                </label>
                <input
                  id="new-tag-name"
                  type="text"
                  maxLength={60}
                  placeholder="es. slow burn"
                  value={newTagName}
                  onChange={(event) => setNewTagName(event.target.value)}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="new-tag-color" className={labelClass}>
                  Colore (opzionale)
                </label>
                <input
                  id="new-tag-color"
                  type="text"
                  maxLength={7}
                  placeholder="#a78bfa"
                  value={newTagColor}
                  onChange={(event) => setNewTagColor(event.target.value)}
                  className={inputClass}
                />
              </div>
              <label className="inline-flex min-h-10 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={newTagSpoiler}
                  onChange={(event) => setNewTagSpoiler(event.target.checked)}
                  className="h-4 w-4 accent-[var(--accent)]"
                />
                Spoiler
              </label>
              <Button size="sm" onClick={() => void handleCreateTag()} disabled={saving}>
                Crea tag
              </Button>
            </div>
          </div>
        ) : null}

        {entry ? (
          <div className="mt-6 border-t border-border pt-5">
            {!confirmDelete ? (
              <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(true)} disabled={saving}>
                Rimuovi dalla libreria
              </Button>
            ) : (
              <div className="rounded-xl border border-red-400/40 bg-red-950/30 p-4">
                <p className="text-sm text-red-100">
                  Rimuovere il titolo dalla libreria elimina anche voto, note, date e progresso di questo record.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleDelete()}
                    disabled={saving}
                  >
                    {saving ? "Rimozione…" : "Confermi: rimuovi"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setConfirmDelete(false)}
                    disabled={saving}
                  >
                    Annulla
                  </Button>
                </div>
              </div>
            )}
          </div>
        ) : null}
      </section>
    </div>
  );
}
