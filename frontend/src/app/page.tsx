const highlights = [
  {
    title: "Tracker personale",
    description:
      "Watchlist, in visione, completati, pausa e abbandonati. Progresso episodi e voto personale, sempre sotto il tuo controllo.",
  },
  {
    title: "Ranking flessibili",
    description:
      "Classifiche generali o per genere, con filtri combinabili e confronto con il voto della community quando disponibile.",
  },
  {
    title: "Dati tuoi",
    description:
      "Nessun tracciamento di terze parti: export JSON e backup pensati fin dall'inizio per rendere i tuoi dati portabili.",
  },
] as const;

export default function Home() {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col px-6 py-10 sm:px-10 sm:py-16">
      <header className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-surface-strong font-semibold text-accent-strong"
          >
            AR
          </span>
          <span className="text-lg font-semibold tracking-tight">AnimeRank</span>
        </div>
        <span className="rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-muted">
          v0.1 · in costruzione
        </span>
      </header>

      <main id="contenuto" className="flex flex-1 flex-col justify-center py-16 sm:py-24">
        <section aria-labelledby="titolo-principale" className="max-w-3xl">
          <p className="mb-4 text-sm font-medium uppercase tracking-[0.18em] text-accent-strong">
            Tracker personale di anime
          </p>
          <h1
            id="titolo-principale"
            className="text-balance text-4xl font-semibold leading-tight tracking-tight sm:text-6xl"
          >
            Le tue liste, i tuoi voti,{" "}
            <span className="text-accent-strong">le classifiche che vuoi</span>.
          </h1>
          <p className="mt-6 max-w-2xl text-pretty text-lg leading-8 text-muted">
            AnimeRank riunisce watchlist, progresso episodi e valutazioni personali in
            un&apos;unica app veloce e accessibile, con classifiche per genere e filtri
            combinabili.
          </p>
        </section>

        <section
          id="funzionalita"
          aria-labelledby="titolo-funzionalita"
          className="mt-14 grid gap-4 sm:grid-cols-3"
        >
          <h2 id="titolo-funzionalita" className="sr-only">
            Funzionalità principali
          </h2>
          {highlights.map((item) => (
            <article
              key={item.title}
              className="rounded-2xl border border-border bg-surface p-6 shadow-[0_1px_0_rgba(255,255,255,0.03)_inset]"
            >
              <h3 className="text-base font-semibold text-foreground">{item.title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted">{item.description}</p>
            </article>
          ))}
        </section>
      </main>

      <footer className="flex flex-col gap-2 border-t border-border pt-6 text-sm text-muted sm:flex-row sm:items-center sm:justify-between">
        <p>AnimeRank v0.1 — Tracker personale</p>
        <p>Accesso riservato · dati privati per impostazione predefinita</p>
      </footer>
    </div>
  );
}
