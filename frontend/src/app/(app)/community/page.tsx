"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { getCsrfToken } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";

type Me = components["schemas"]["MeResponse"];
type UserCard = components["schemas"]["UserCardOut"];
type FriendOut = components["schemas"]["FriendOut"];
type FriendRequests = components["schemas"]["FriendRequestsOut"];
type BlockOut = components["schemas"]["BlockOut"];
type InviteOut = components["schemas"]["InviteOut"];
type InviteCreated = components["schemas"]["InviteCreatedOut"];

const inputClass =
  "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted/70 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong";
const labelClass = "mb-1.5 block text-sm font-medium text-foreground";

const INVITE_STATUS_LABELS: Record<string, string> = {
  ACTIVE: "Attivo",
  REDEEMED: "Riscattato",
  REVOKED: "Revocato",
  EXPIRED: "Scaduto",
};

function extractError(error: unknown, fallback: string): string {
  if (error && typeof error === "object") {
    const candidate = error as { error?: { message?: unknown } };
    if (typeof candidate.error?.message === "string") return candidate.error.message;
  }
  return fallback;
}

export default function CommunityPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [friends, setFriends] = useState<FriendOut[]>([]);
  const [requests, setRequests] = useState<FriendRequests>({ incoming: [], outgoing: [] });
  const [blocks, setBlocks] = useState<BlockOut[]>([]);
  const [invites, setInvites] = useState<InviteOut[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<UserCard[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteDays, setInviteDays] = useState("7");
  const [createdInvite, setCreatedInvite] = useState<InviteCreated | null>(null);

  async function refreshSocial() {
    const [friendsResult, requestsResult, blocksResult] = await Promise.all([
      api.GET("/api/v1/friends"),
      api.GET("/api/v1/friends/requests"),
      api.GET("/api/v1/blocks"),
    ]);
    if (friendsResult.response.status === 401 || requestsResult.response.status === 401) {
      router.replace("/login");
      return;
    }
    if (friendsResult.data) setFriends(friendsResult.data);
    if (requestsResult.data) setRequests(requestsResult.data);
    if (blocksResult.data) setBlocks(blocksResult.data);
  }

  async function refreshInvites() {
    const result = await api.GET("/api/v1/invites");
    if (result.response.status === 200 && result.data) setInvites(result.data);
    if (result.response.status === 403 || result.response.status === 401) setInvites([]);
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      api.GET("/api/v1/me"),
      api.GET("/api/v1/friends"),
      api.GET("/api/v1/friends/requests"),
      api.GET("/api/v1/blocks"),
      api.GET("/api/v1/invites"),
    ])
      .then(([meResult, friendsResult, requestsResult, blocksResult, invitesResult]) => {
        if (!active) return;
        if (meResult.response.status === 401) {
          router.replace("/login");
          return;
        }
        if (meResult.data) setMe(meResult.data);
        if (friendsResult.data) setFriends(friendsResult.data);
        if (requestsResult.data) setRequests(requestsResult.data);
        if (blocksResult.data) setBlocks(blocksResult.data);
        if (invitesResult.response.status === 200 && invitesResult.data) {
          setInvites(invitesResult.data);
        }
        if (!meResult.data) setError("Impossibile caricare la pagina Community. Riprova.");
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

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActionError(null);
    setNotice(null);
    const query = searchQuery.trim();
    if (query.length < 2) {
      setActionError("Inserisci almeno 2 caratteri per cercare un profilo.");
      return;
    }
    setSearching(true);
    try {
      const { data, response, error: apiError } = await api.GET("/api/v1/users/search", {
        params: { query: { q: query, limit: 20 } },
      });
      if (response.status === 200 && data) {
        setSearchResults(data.items);
      } else {
        setActionError(extractError(apiError, "Ricerca profili non riuscita. Riprova."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setSearching(false);
    }
  }

  async function sendFriendRequest(username: string) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.POST("/api/v1/friends/requests", {
        body: { username },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201) {
        setNotice(`Richiesta di amicizia inviata a @${username}.`);
        await refreshSocial();
      } else if (response.status === 401) {
        router.replace("/login");
      } else {
        setActionError(extractError(apiError, "Impossibile inviare la richiesta di amicizia."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function acceptRequest(requestId: number) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.POST(
        "/api/v1/friends/requests/{request_id}/accept",
        {
          params: { path: { request_id: requestId } },
          headers: { "X-CSRFToken": csrfToken },
        },
      );
      if (response.status === 200 && data) {
        setRequests(data);
        setNotice("Richiesta accettata.");
        await refreshSocial();
      } else {
        setActionError(extractError(apiError, "Impossibile accettare la richiesta."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function rejectRequest(requestId: number) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.POST(
        "/api/v1/friends/requests/{request_id}/reject",
        {
          params: { path: { request_id: requestId } },
          headers: { "X-CSRFToken": csrfToken },
        },
      );
      if (response.status === 204) {
        setNotice("Richiesta rifiutata.");
        await refreshSocial();
      } else {
        setActionError(extractError(apiError, "Impossibile rifiutare la richiesta."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function removeFriendship(friendshipId: number, label: string) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.DELETE("/api/v1/friends/{friendship_id}", {
        params: { path: { friendship_id: friendshipId } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204) {
        setNotice(label);
        await refreshSocial();
      } else {
        setActionError(extractError(apiError, "Impossibile completare l'operazione."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function blockUser(username: string) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.POST("/api/v1/blocks", {
        body: { username },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201) {
        setNotice(`Utente @${username} bloccato: amicizia e visibilità revocate subito.`);
        await refreshSocial();
        setSearchResults((previous) =>
          previous ? previous.filter((item) => item.username !== username) : previous,
        );
      } else {
        setActionError(extractError(apiError, "Impossibile bloccare l'utente."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function unblockUser(username: string) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.DELETE("/api/v1/blocks/{username}", {
        params: { path: { username } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 204) {
        setNotice(`Utente @${username} sbloccato.`);
        await refreshSocial();
      } else {
        setActionError(extractError(apiError, "Impossibile sbloccare l'utente."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateInvite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setActionError(null);
    setNotice(null);
    setCreatedInvite(null);
    const parsedDays = Number(inviteDays);
    if (!Number.isInteger(parsedDays) || parsedDays < 1 || parsedDays > 90) {
      setActionError("La scadenza dell'invito deve essere un intero tra 1 e 90 giorni.");
      setBusy(false);
      return;
    }
    try {
      const csrfToken = await getCsrfToken();
      const { data, response, error: apiError } = await api.POST("/api/v1/invites", {
        body: { email: inviteEmail.trim(), expiresInDays: parsedDays },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 201 && data) {
        setCreatedInvite(data);
        setInviteEmail("");
        setNotice("Invito creato: il token è mostrato una sola volta, copialo ora.");
        await refreshInvites();
      } else {
        setActionError(extractError(apiError, "Impossibile creare l'invito."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeInvite(inviteId: number) {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const csrfToken = await getCsrfToken();
      const { response, error: apiError } = await api.POST("/api/v1/invites/{invite_id}/revoke", {
        params: { path: { invite_id: inviteId } },
        headers: { "X-CSRFToken": csrfToken },
      });
      if (response.status === 200) {
        setNotice("Invito revocato.");
        await refreshInvites();
      } else {
        setActionError(extractError(apiError, "Impossibile revocare l'invito."));
      }
    } catch {
      setActionError("Impossibile contattare il server. Riprova.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-surface" />
        <div className="h-40 animate-pulse rounded-2xl border border-border bg-surface" />
        <div className="h-40 animate-pulse rounded-2xl border border-border bg-surface" />
        <p role="status" className="text-sm text-muted">
          Caricamento della Community…
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Community non disponibile</h1>
        <p role="alert" className="mt-2 text-sm text-muted">
          {error}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">
          Condivisione privata
        </p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight">Community</h1>
        <p className="mt-1.5 text-sm text-muted">
          Cerca profili ricercabili, gestisci richieste di amicizia e blocchi. La visibilità dei contenuti resta sempre sotto il controllo del proprietario del profilo.
        </p>
      </header>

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

      <section aria-labelledby="titolo-cerca-profili" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
        <h2 id="titolo-cerca-profili" className="text-lg font-semibold">
          Cerca profili
        </h2>
        <p className="mt-1 text-sm text-muted">
          Vengono mostrati solo gli utenti che hanno scelto di essere ricercabili, con nome visualizzato e avatar.
        </p>
        <form onSubmit={(event) => void handleSearch(event)} className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label htmlFor="community-search" className={labelClass}>
              Username o nome visualizzato
            </label>
            <input
              id="community-search"
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              className={inputClass}
              placeholder="Almeno 2 caratteri…"
            />
          </div>
          <Button type="submit" variant="secondary" disabled={searching}>
            {searching ? "Ricerca…" : "Cerca profili"}
          </Button>
        </form>
        {searchResults !== null ? (
          searchResults.length === 0 ? (
            <p className="mt-4 text-sm text-muted">Nessun profilo ricercabile trovato.</p>
          ) : (
            <ul className="mt-4 space-y-2">
              {searchResults.map((user) => (
                <li
                  key={user.username}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3"
                >
                  <div className="min-w-0">
                    <Link
                      href={`/users/${user.username}`}
                      className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      {user.displayName}
                    </Link>
                    <p className="text-xs text-muted">@{user.username}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link
                      href={`/users/${user.username}`}
                      className="inline-flex h-8 items-center rounded-lg border border-border bg-surface-strong px-3 text-sm font-medium hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      Profilo
                    </Link>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => void sendFriendRequest(user.username)}
                      disabled={busy}
                    >
                      Chiedi amicizia
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void blockUser(user.username)}
                      disabled={busy}
                    >
                      Blocca
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-labelledby="titolo-richieste" className="min-w-0 rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-richieste" className="text-lg font-semibold">
            Richieste di amicizia
          </h2>
          <h3 className="mt-3 text-sm font-semibold uppercase tracking-wide text-muted">
            Ricevute ({requests.incoming.length})
          </h3>
          {requests.incoming.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nessuna richiesta ricevuta.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {requests.incoming.map((request) => (
                <li
                  key={request.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3"
                >
                  <Link
                    href={`/users/${request.user.username}`}
                    className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                  >
                    {request.user.displayName}{" "}
                    <span className="text-xs text-muted">@{request.user.username}</span>
                  </Link>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => void acceptRequest(request.id)}
                      disabled={busy}
                    >
                      Accetta
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void rejectRequest(request.id)}
                      disabled={busy}
                    >
                      Rifiuta
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void blockUser(request.user.username)}
                      disabled={busy}
                    >
                      Blocca
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <h3 className="mt-5 text-sm font-semibold uppercase tracking-wide text-muted">
            Inviate ({requests.outgoing.length})
          </h3>
          {requests.outgoing.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Nessuna richiesta inviata in attesa.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {requests.outgoing.map((request) => (
                <li
                  key={request.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3"
                >
                  <span>
                    {request.user.displayName}{" "}
                    <span className="text-xs text-muted">@{request.user.username}</span>
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      void removeFriendship(request.id, "Richiesta di amicizia annullata.")
                    }
                    disabled={busy}
                  >
                    Annulla
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-labelledby="titolo-amici" className="min-w-0 rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-amici" className="text-lg font-semibold">
            I miei amici ({friends.length})
          </h2>
          {friends.length === 0 ? (
            <p className="mt-3 text-sm text-muted">
              Non hai ancora amici accettati. Cerca un profilo ricercabile o invia una richiesta per username.
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {friends.map((friend) => (
                <li
                  key={friend.friendshipId}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3"
                >
                  <div className="min-w-0">
                    <Link
                      href={`/users/${friend.user.username}`}
                      className="font-medium hover:text-accent-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
                    >
                      {friend.user.displayName}
                    </Link>
                    <p className="text-xs text-muted">@{friend.user.username}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void removeFriendship(friend.friendshipId, "Amico rimosso.")}
                      disabled={busy}
                    >
                      Rimuovi
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void blockUser(friend.user.username)}
                      disabled={busy}
                    >
                      Blocca
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section aria-labelledby="titolo-blocchi" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
        <h2 id="titolo-blocchi" className="text-lg font-semibold">
          Utenti bloccati ({blocks.length})
        </h2>
        <p className="mt-1 text-sm text-muted">
          Un blocco impedisce nuove richieste e revoca immediatamente amicizia e visibilità del profilo in entrambe le direzioni.
        </p>
        {blocks.length === 0 ? (
          <p className="mt-3 text-sm text-muted">Non hai bloccato nessun utente.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {blocks.map((block) => (
              <li
                key={block.user.username}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3"
              >
                <span>
                  {block.user.displayName}{" "}
                  <span className="text-xs text-muted">@{block.user.username}</span>
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => void unblockUser(block.user.username)}
                  disabled={busy}
                >
                  Sblocca
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {me?.canInvite ? (
        <section aria-labelledby="titolo-inviti" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
          <h2 id="titolo-inviti" className="text-lg font-semibold">
            Inviti
          </h2>
          <p className="mt-1 text-sm text-muted">
            Crea inviti monouso con scadenza e binding email opzionale. Il token è mostrato una sola volta e non è recuperabile; la registrazione funziona solo quando la modalità è «Solo su invito».
          </p>
          <form onSubmit={(event) => void handleCreateInvite(event)} className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_160px_auto] sm:items-end" noValidate>
            <div>
              <label htmlFor="invite-email" className={labelClass}>
                Email destinatario (opzionale)
              </label>
              <input
                id="invite-email"
                type="email"
                value={inviteEmail}
                onChange={(event) => setInviteEmail(event.target.value)}
                className={inputClass}
                placeholder="amico@example.com"
              />
            </div>
            <div>
              <label htmlFor="invite-days" className={labelClass}>
                Scadenza (giorni)
              </label>
              <input
                id="invite-days"
                type="number"
                min={1}
                max={90}
                value={inviteDays}
                onChange={(event) => setInviteDays(event.target.value)}
                className={inputClass}
              />
            </div>
            <Button type="submit" disabled={busy}>
              {busy ? "Creazione…" : "Crea invito"}
            </Button>
          </form>
          {createdInvite ? (
            <div className="mt-4 rounded-xl border border-accent/50 bg-background/60 p-4">
              <p className="text-sm font-medium">Invito #{createdInvite.id} creato per {createdInvite.emailBinding || "qualsiasi email"}</p>
              <p className="mt-1 text-xs text-muted">
                Scade il {new Date(createdInvite.expiresAt).toLocaleString("it-IT")}. Copia ora il token: non verrà più mostrato.
              </p>
              <label htmlFor="created-invite-token" className="mt-3 mb-1.5 block text-xs font-medium text-muted">
                Token invito
              </label>
              <input
                id="created-invite-token"
                readOnly
                value={createdInvite.token}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 font-mono text-xs text-foreground"
                onFocus={(event) => event.currentTarget.select()}
              />
              <p className="mt-2 break-all text-xs text-muted">
                Link di registrazione:{" "}
                <code>{`/register?invite=${createdInvite.token}`}</code>
              </p>
            </div>
          ) : null}
          {invites.length === 0 ? (
            <p className="mt-4 text-sm text-muted">Nessun invito creato.</p>
          ) : (
            <ul className="mt-4 space-y-2">
              {invites.map((invite) => (
                <li
                  key={invite.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/40 p-3 text-sm"
                >
                  <div className="min-w-0">
                    <span className="font-medium">Invito #{invite.id}</span>{" "}
                    <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted">
                      {INVITE_STATUS_LABELS[invite.status] ?? invite.status}
                    </span>
                    <p className="mt-1 text-xs text-muted">
                      {invite.emailBinding ? `Email: ${invite.emailBinding} · ` : "Nessun binding email · "}
                      Scade {new Date(invite.expiresAt).toLocaleString("it-IT")} · Creato da {invite.createdBy ?? "—"}
                      {invite.redeemedBy ? ` · Riscattato da ${invite.redeemedBy}` : ""}
                    </p>
                  </div>
                  {invite.status === "ACTIVE" ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void revokeInvite(invite.id)}
                      disabled={busy}
                    >
                      Revoca
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
    </div>
  );
}
