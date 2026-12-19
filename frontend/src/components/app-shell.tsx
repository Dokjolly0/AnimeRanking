"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { logoutCurrentSession } from "@/lib/api/auth";
import { api, type components } from "@/lib/api/client";
import { cn } from "@/lib/utils";

type Me = components["schemas"]["MeResponse"];

const NAV_ITEMS = [
  { href: "/", label: "Dashboard" },
  { href: "/explore", label: "Esplora" },
  { href: "/library", label: "Le mie liste" },
  { href: "/collections", label: "Collezioni" },
  { href: "/rankings", label: "Ranking" },
  { href: "/stats", label: "Statistiche" },
  { href: "/community", label: "Community" },
  { href: "/settings", label: "Impostazioni" },
] as const;

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [loggingOut, setLoggingOut] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    api
      .GET("/api/v1/me")
      .then(({ data, response }) => {
        if (!active) return;
        if (response.status === 200 && data) {
          setMe(data);
          setState("ready");
          return;
        }
        if (response.status === 401) {
          const next =
            pathname && pathname !== "/login" ? `?next=${encodeURIComponent(pathname)}` : "";
          router.replace(`/login${next}`);
          return;
        }
        setState("error");
      })
      .catch(() => {
        if (active) setState("error");
      });
    return () => {
      active = false;
    };
  }, [pathname, refreshKey, router]);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logoutCurrentSession();
    } catch {
      // Anche in caso di errore di rete si torna al login: la sessione sarà
      // rivalutata dalla guardia alla pagina successiva.
    } finally {
      setLoggingOut(false);
      router.replace("/login");
    }
  }

  if (state === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <p role="status" className="text-sm text-muted">
          Caricamento della sessione…
        </p>
      </main>
    );
  }

  if (state === "error" || !me) {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-6 text-center">
          <h1 className="text-lg font-semibold">Impossibile verificare la sessione</h1>
          <p className="mt-2 text-sm text-muted">
            Controlla la connessione al server e riprova.
          </p>
          <Button
            className="mt-4"
            onClick={() => {
              setState("loading");
              setRefreshKey((key) => key + 1);
            }}
          >
            Riprova
          </Button>
        </div>
      </main>
    );
  }

  const isCurrent = (href: string) =>
    href === "/" ? pathname === "/" : Boolean(pathname?.startsWith(href));

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-6 px-4 py-5 sm:px-6 lg:flex-row lg:gap-8 lg:py-8">
      <aside className="flex flex-col gap-5 lg:w-56 lg:shrink-0">
        <div className="flex items-center justify-between gap-3 lg:flex-col lg:items-start">
          <Link
            href="/"
            className="flex items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong"
          >
            <span
              aria-hidden="true"
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-surface-strong text-sm font-semibold text-accent-strong"
            >
              AR
            </span>
            <span className="text-base font-semibold tracking-tight">AnimeRank</span>
          </Link>
          <span className="rounded-full border border-border bg-surface px-2.5 py-1 text-xs text-muted lg:hidden">
            {me.displayName}
          </span>
        </div>

        <nav aria-label="Navigazione principale" className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1 lg:mx-0 lg:flex-col lg:px-0">
          {NAV_ITEMS.map((item) => {
            const current = isCurrent(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={current ? "page" : undefined}
                className={cn(
                  "whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong",
                  current
                    ? "bg-surface-strong text-accent-strong"
                    : "text-muted hover:bg-surface hover:text-foreground",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden rounded-2xl border border-border bg-surface p-4 lg:block">
          <p className="truncate text-sm font-medium">{me.displayName}</p>
          <p className="mt-0.5 text-xs text-muted">
            @{me.username} · {me.roleLabel}
          </p>
          <Button
            variant="secondary"
            size="sm"
            className="mt-3 w-full"
            onClick={() => void handleLogout()}
            disabled={loggingOut}
          >
            {loggingOut ? "Uscita…" : "Esci"}
          </Button>
        </div>

        <Button
          variant="ghost"
          size="sm"
          className="self-start lg:hidden"
          onClick={() => void handleLogout()}
          disabled={loggingOut}
        >
          {loggingOut ? "Uscita…" : "Esci"}
        </Button>
      </aside>

      <main id="contenuto" className="min-w-0 flex-1">
        {children}
      </main>
    </div>
  );
}
