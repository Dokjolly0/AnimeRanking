import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

const OWNER = { username: "e2e_owner", password: "E2E-Owner-Password-2026!" };
const VIEWER = { username: "e2e_viewer", password: "E2E-Viewer-Password-2026!" };

function generateTotp(secret: string): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const clean = secret.toUpperCase().replace(/=+$/g, "").replace(/\s+/g, "");
  let bits = "";
  for (const char of clean) {
    const index = alphabet.indexOf(char);
    if (index === -1) throw new Error(`Carattere base32 non valido: ${char}`);
    bits += index.toString(2).padStart(5, "0");
  }
  const key = Buffer.alloc(Math.floor(bits.length / 8));
  for (let i = 0; i < key.length; i += 1) {
    key[i] = Number.parseInt(bits.slice(i * 8, i * 8 + 8), 2);
  }
  const counter = Math.floor(Date.now() / 1000 / 30);
  const counterBuffer = Buffer.alloc(8);
  counterBuffer.writeBigUInt64BE(BigInt(counter));
  const digest = createHmac("sha1", key).update(counterBuffer).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const value =
    (((digest[offset] & 0x7f) << 24) |
      ((digest[offset + 1] & 0xff) << 16) |
      ((digest[offset + 2] & 0xff) << 8) |
      (digest[offset + 3] & 0xff)) %
    1_000_000;
  return value.toString().padStart(6, "0");
}

async function freshTotp(secret: string): Promise<string> {
  // Evita di generare un codice a ridosso del cambio finestra (30 s): in CI
  // il click potrebbe avvenire nella finestra successiva e fallire a caso.
  const windowMs = 30_000;
  const remaining = windowMs - (Date.now() % windowMs);
  // Almeno 15 s di validità residua: copre hydration, fill, click e latenza CI.
  if (remaining < 15_000) {
    await new Promise((resolve) => setTimeout(resolve, remaining + 500));
  }
  return generateTotp(secret);
}

async function login(page: Page, credentials: { username: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(credentials.username);
  await page.getByLabel("Password").fill(credentials.password);
  await page.getByRole("button", { name: "Accedi" }).click();
}

test("flusso completo owner: guardia, login, Esplora, tracker, dashboard, libreria, ranking, MFA, export e logout-all", async ({
  page,
}) => {
  // 1. Guardia sessione: senza login si viene rediretti a /login?next=...
  await page.goto("/library");
  await expect(page).toHaveURL(/\/login\?next=%2Flibrary/);
  await expect(page.getByRole("heading", { name: "Accedi al tuo tracker" })).toBeVisible();

  // Credenziali errate: messaggio di errore, nessun accesso.
  await page.getByLabel("Username").fill("utente_inesistente");
  await page.getByLabel("Password").fill("Password-Sbagliata-123");
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(
    page.locator('div[role="alert"]', { hasText: "Credenziali non valide" }),
  ).toBeVisible();

  // Login proprietario senza MFA (non ancora attivata).
  await login(page, OWNER);
  await expect(page).toHaveURL("http://localhost:3000/");
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
  await expect(page.getByText("0 titoli in libreria")).toBeVisible();

  // 2. Esplora: ricerca paginata nel catalogo locale.
  await page.getByRole("link", { name: "Esplora", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Esplora", level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Aggiungi anime mancante" })).toBeVisible();
  await page.getByLabel("Cerca un anime nel catalogo").fill("Romance E2E");
  await page.getByRole("button", { name: "Cerca" }).click();
  await expect(page.getByRole("link", { name: /Romance E2E Uno/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Romance E2E Due/ })).toBeVisible();
  await expect(page.getByText("2 titoli trovati")).toBeVisible();

  // 3. Scheda anime: dettagli, voto esterno, aggiunta e tracking completo.
  await page.getByRole("link", { name: /Romance E2E Uno/ }).click();
  await expect(page).toHaveURL(/\/anime\/\d+$/);
  await expect(page.getByRole("heading", { name: "Romance E2E Uno", level: 1 })).toBeVisible();
  await expect(page.getByText("Koi E2E Ichi").first()).toBeVisible();
  await expect(page.getByText("Voto community esterna")).toBeVisible();
  await expect(
    page.locator('aside[aria-labelledby="titolo-voto-esterno"]').getByText("8,5"),
  ).toBeVisible();
  await expect(page.getByText(/Fonte: fake/)).toBeVisible();
  await expect(page.getByText("Non disponibile dalla fonte")).toHaveCount(0);

  await page.getByRole("button", { name: "Aggiungi alla watchlist" }).click();
  await expect(page.getByText("Aggiunto alla watchlist come «Da guardare».")).toBeVisible();
  await expect(page.getByText("Versione 1")).toBeVisible();

  await page.getByLabel("Stato di visione").selectOption("WATCHING");
  await expect(page.getByRole("status").filter({ hasText: "Stato aggiornato." })).toBeVisible();
  await expect(page.getByText("Versione 2")).toBeVisible();

  await page.getByRole("button", { name: "+1 episodio" }).click();
  await expect(page.getByText("1/12")).toBeVisible();
  await page.getByRole("button", { name: "+1 episodio" }).click();
  await expect(page.getByText("2/12")).toBeVisible();
  await expect(page.getByText("Ciclo corrente", { exact: true })).toBeVisible();
  await expect(page.getByText("2 episodi in tutti i cicli")).toBeVisible();

  await page.getByLabel("Voto personale (1–10, facoltativo)").fill("9,5");
  await page.getByRole("button", { name: "Salva voto" }).click();
  await expect(page.getByText("Voto attuale: 9,5")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "Voto personale salvato." })).toBeVisible();

  await page.getByRole("button", { name: "Aggiungi ai preferiti" }).click();
  await expect(page.getByRole("button", { name: "Rimuovi dai preferiti" })).toBeVisible();

  await page.getByLabel("Nota privata").fill("Nota E2E");
  await page.getByRole("button", { name: "Salva nota" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Nota salvata." })).toBeVisible();

  // Recensione v0.2 separata dalla nota, con spoiler e visibilità.
  await page.locator("#review-body").fill("Recensione E2E con spoiler");
  await page.getByLabel("Contiene spoiler").check();
  await page.getByLabel("Visibilità recensione").selectOption("FRIENDS");
  await page.getByRole("button", { name: "Salva recensione" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Recensione salvata." })).toBeVisible();
  await expect(page.getByText(/Recensione salvata · contiene spoiler · visibilità amici/)).toBeVisible();

  await page.getByLabel("Inizio").fill("2026-12-01");
  await page.getByLabel("Fine").fill("2026-12-10");
  await page.getByRole("button", { name: "Salva date" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Date aggiornate." })).toBeVisible();

  // Valutazioni secondarie v0.2: media dei criteri compilati senza toccare il voto principale.
  await page.getByLabel("Trama").fill("8,5");
  await page.getByLabel("Personaggi").fill("9,0");
  await page.getByRole("button", { name: "Salva valutazioni secondarie" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Valutazioni secondarie salvate." }),
  ).toBeVisible();
  await expect(page.getByText("Media criteri: 8,75 (2)")).toBeVisible();
  await expect(page.getByText("Voto attuale: 9,5")).toBeVisible();

  // Tag personali v0.2: creazione dal form rapido della scheda e assegnazione al record.
  await page.getByLabel("Nuovo tag").fill("slow burn");
  await page.getByRole("button", { name: "Crea tag" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Tag creato e assegnato." })).toBeVisible();
  await expect(page.getByRole("checkbox", { name: /slow burn/ })).toBeChecked();

  // 4. Dashboard: riepilogo, in visione con +1 episodio e genere preferito.
  await page.getByRole("link", { name: "Dashboard", exact: true }).click();
  await expect(page).toHaveURL("http://localhost:3000/");
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
  await expect(page.getByText("1 titoli in libreria")).toBeVisible();
  await expect(page.getByText("2/12")).toBeVisible();
  await page.getByRole("button", { name: "+1 episodio" }).click();
  await expect(page.getByText("3/12")).toBeVisible();

  // 5. Le mie liste: filtri e dati del record.
  await page.getByRole("link", { name: "Le mie liste", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Le mie liste", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Romance E2E Uno" })).toBeVisible();
  await expect(page.getByText("3/12").first()).toBeVisible();
  await expect(page.getByText("9,5").first()).toBeVisible();
  await expect(page.getByText("★ Preferito")).toBeVisible();
  await expect(page.getByText("Nota E2E")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: /slow burn/ })).toBeVisible();
  await page.getByLabel("Stato di visione").selectOption("COMPLETED");
  await expect(page.getByText("Nessun titolo corrisponde ai filtri selezionati.")).toBeVisible();
  await page.getByRole("button", { name: "Azzera filtri" }).first().click();
  await expect(page.getByRole("link", { name: "Romance E2E Uno" })).toBeVisible();

  // 5b. Collezioni v0.3: creazione di un ranking manuale, aggiunta e riordino accessibile.
  await page.getByRole("link", { name: "Collezioni", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Collezioni", level: 1 })).toBeVisible();
  await page.getByLabel("Nome").fill("Top E2E");
  await page.getByLabel("Descrizione (opzionale)").fill("Ranking manuale end-to-end");
  await page.getByRole("button", { name: "Crea collezione" }).click();
  await expect(page).toHaveURL(/\/collections\/\d+$/);
  await expect(page.getByRole("heading", { name: "Top E2E", level: 1 })).toBeVisible();
  await expect(page.getByText("Versione 1")).toBeVisible();
  for (const title of ["Romance E2E Uno", "Romance E2E Due"]) {
    await page.getByLabel("Cerca un anime nel catalogo").fill(title);
    await page.getByRole("button", { name: "Cerca" }).click();
    await expect(page.getByRole("button", { name: "Aggiungi", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Aggiungi", exact: true }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Anime aggiunto alla collezione." }),
    ).toBeVisible();
    await expect(
      page
        .locator('section[aria-labelledby="titolo-ordine-manuale"] ol li')
        .filter({ hasText: title }),
    ).toHaveCount(1);
  }
  await expect(page.getByText("Versione 3")).toBeVisible();
  await page.getByRole("button", { name: "Sposta su Romance E2E Due" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Ordine aggiornato." })).toBeVisible();
  await expect(page.getByText("Versione 4")).toBeVisible();
  await expect(page.locator("ol li").first()).toContainText("Romance E2E Due");

  // 6. Ranking: personale e poi esterno, con scope dichiarato.
  await page.getByRole("link", { name: "Ranking", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Ranking", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ranking personale" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Romance E2E Uno" })).toBeVisible();
  await expect(page.getByText("9,5", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("my-rated-anime")).toBeVisible();

  await page.getByLabel("Sorgente").selectOption("external");
  await page.getByRole("button", { name: "Mostra ranking" }).click();
  await expect(page.getByRole("heading", { name: "Ranking esterno" })).toBeVisible();
  await expect(page.getByText("external-snapshots:local-catalog")).toBeVisible();
  await expect(page.getByText("8,5", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/Fonte: fake/).first()).toBeVisible();

  await page.getByLabel("Sorgente").selectOption("criterion");
  await page.getByLabel("Criterio secondario").selectOption("plot");
  await page.getByRole("button", { name: "Mostra ranking" }).click();
  await expect(page.getByRole("heading", { name: "Ranking per criterio: Trama" })).toBeVisible();
  await expect(page.getByText("my-criterion:plot")).toBeVisible();
  await expect(page.getByText("8,5", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Voto personale: 9,5")).toBeVisible();
  await expect(page.getByRole("link", { name: "Romance E2E Uno" })).toBeVisible();

  await page.getByLabel("Sorgente").selectOption("difference");
  await page.getByRole("button", { name: "Mostra ranking" }).click();
  await expect(
    page.getByRole("heading", { name: "Sopra/sotto community esterna" }),
  ).toBeVisible();
  await expect(page.getByText("community-difference:local-catalog")).toBeVisible();
  await expect(page.getByText("+1,0", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Tuo voto: 9,5")).toBeVisible();
  await expect(page.getByText("Esterno: 8,5")).toBeVisible();

  await page.getByLabel("Sorgente").selectOption("hidden-gems");
  await page.getByRole("button", { name: "Mostra ranking" }).click();
  await expect(page.getByRole("heading", { name: "Hidden gems" })).toBeVisible();
  await expect(page.getByText(/hidden-gems:local-catalog/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Romance E2E Due" })).toBeVisible();
  await expect(page.locator("ol li").first()).toContainText("Romance E2E Due");
  await expect(page.getByText(/Popolarità 800/)).toBeVisible();

  // 6b. Statistiche v0.3: aggregati, confronto community e attività mensile.
  await page.getByRole("link", { name: "Statistiche", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Statistiche", level: 1 })).toBeVisible();
  await expect(page.getByText("3", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sopra o sotto la community esterna" })).toBeVisible();
  await expect(page.getByText("+1,0", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Attività mensile" })).toBeVisible();

  // 7. Impostazioni: profilo, attivazione MFA TOTP, export JSON, logout-all.
  await page.getByRole("link", { name: "Impostazioni", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Impostazioni", level: 1 })).toBeVisible();
  await expect(page.getByText("e2e_owner").first()).toBeVisible();
  await expect(page.getByText("Super Admin").first()).toBeVisible();

  await expect(page.getByText("Apri nell'app TOTP (otpauth://)")).toBeVisible();
  const secret = (await page.locator('section[aria-labelledby="titolo-sicurezza"] code').textContent())?.trim();
  expect(secret, "Segreto TOTP non trovato nella pagina Impostazioni").toBeTruthy();
  const totpCode = await freshTotp(secret as string);
  await page.getByLabel("2. Conferma con il codice a 6 cifre").fill(totpCode);
  await page.getByRole("button", { name: "Attiva MFA" }).click();
  await expect(page.getByText("MFA attiva su questo account.")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "MFA attivata" })).toBeVisible();

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Scarica export JSON" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("animerank-export.json");
  const downloadPath = await download.path();
  expect(downloadPath).toBeTruthy();
  const exported = JSON.parse(readFileSync(downloadPath as string, "utf-8")) as {
    schemaVersion: number;
    entries: Array<Record<string, unknown>>;
    user: { username: string };
  };
  expect(exported.schemaVersion).toBe(1);
  expect(exported.user.username).toBe("e2e_owner");
  expect(exported.entries).toHaveLength(1);
  expect(exported.entries[0]).toMatchObject({
    title: "Romance E2E Uno",
    status: "WATCHING",
    progress: 3,
    score: 9.5,
    favorite: true,
    privateNote: "Nota E2E",
    startedOn: "2026-12-01",
    completedOn: "2026-12-10",
    review: {
      body: "Recensione E2E con spoiler",
      spoiler: true,
      visibility: "FRIENDS",
    },
  });

  // Export CSV e importazione in due fasi (anteprima + conferma) dello stesso JSON.
  const [csvDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Scarica export CSV" }).click(),
  ]);
  expect(csvDownload.suggestedFilename()).toBe("animerank-export.csv");
  const csvPath = await csvDownload.path();
  expect(csvPath).toBeTruthy();
  const csvText = readFileSync(csvPath as string, "utf-8");
  expect(csvText.startsWith("animeId,title,")).toBe(true);
  expect(csvText).toContain("Romance E2E Uno");
  await expect(page.getByRole("status").filter({ hasText: "Export CSV generato" })).toBeVisible();

  await page.locator("#import-file").setInputFiles({
    name: "animerank-export.json",
    mimeType: "application/json",
    buffer: readFileSync(downloadPath as string),
  });
  await page.getByRole("button", { name: "Anteprima importazione" }).click();
  await expect(page.getByRole("heading", { name: "Risultato anteprima" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Conteggi anteprima" })).toContainText(/Duplicati\s*1/);
  await expect(page.getByRole("list", { name: "Conteggi anteprima" })).toContainText(/Conflitti\s*0/);
  await page.getByRole("button", { name: "Conferma importazione" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Importazione completata." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Importazione confermata" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Conteggi importazione" })).toContainText(/Creati\s*0/);

  await page.getByRole("button", { name: "Esci da tutti i dispositivi" }).click();
  await expect(page.getByText("Verranno chiuse tutte le sessioni")).toBeVisible();
  await page.getByRole("button", { name: "Confermi: esci da tutti" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Accedi al tuo tracker" })).toBeVisible();

  // La sessione è stata revocata: rotta protetta → di nuovo login.
  await page.goto("/library");
  await expect(page).toHaveURL(/\/login\?next=%2Flibrary/);

  // 8. Nuovo login con MFA obbligatoria.
  await page.getByLabel("Username").fill(OWNER.username);
  await page.getByLabel("Password").fill(OWNER.password);
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(page.getByRole("heading", { name: "Verifica in due passaggi" })).toBeVisible();
  await page.getByLabel("Codice di verifica").fill(await freshTotp(secret as string));
  await page.getByRole("button", { name: "Verifica e accedi" }).click();
  // Il parametro next=/library della rotta protetta viene rispettato dopo il login MFA.
  await expect(page).toHaveURL("http://localhost:3000/library");
  await expect(page.getByRole("heading", { name: "Le mie liste", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Romance E2E Uno" })).toBeVisible();
});

test.describe("utente ordinario e layout mobile 360px", () => {
  test.use({ viewport: { width: 360, height: 800 } });

  test("nessun quick-add, navigazione utilizzabile e nessun overflow orizzontale", async ({ page }) => {
    await login(page, VIEWER);
    await expect(page).toHaveURL("http://localhost:3000/");
    await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();

    const assertNoHorizontalOverflow = async (label: string) => {
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(overflow, `Overflow orizzontale su ${label}: ${overflow}px`).toBeLessThanOrEqual(1);
    };

    await assertNoHorizontalOverflow("Dashboard");
    await expect(page.getByText("La tua libreria è ancora vuota.")).toHaveCount(0);

    await page.getByRole("link", { name: "Esplora", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Esplora", level: 1 })).toBeVisible();
    await expect(page.getByRole("button", { name: "Aggiungi anime mancante" })).toHaveCount(0);
    await assertNoHorizontalOverflow("Esplora");

    await page.getByLabel("Cerca un anime nel catalogo").fill("Romance E2E");
    await page.getByRole("button", { name: "Cerca" }).click();
    await expect(page.getByRole("link", { name: /Romance E2E Uno/ })).toBeVisible();
    await assertNoHorizontalOverflow("Esplora con risultati");

    await page.getByRole("link", { name: "Le mie liste", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Le mie liste", level: 1 })).toBeVisible();
    await expect(page.getByText("La tua libreria è ancora vuota.")).toBeVisible();
    await assertNoHorizontalOverflow("Le mie liste");

    await page.getByRole("link", { name: "Ranking", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Ranking", level: 1 })).toBeVisible();
    await assertNoHorizontalOverflow("Ranking");

    await page.getByRole("link", { name: "Statistiche", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Statistiche", level: 1 })).toBeVisible();
    await assertNoHorizontalOverflow("Statistiche");

    await page.getByRole("link", { name: "Community", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Community", level: 1 })).toBeVisible();
    await assertNoHorizontalOverflow("Community");

    await page.getByRole("link", { name: "Impostazioni", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Impostazioni", level: 1 })).toBeVisible();
    await expect(page.locator("#contenuto").getByText("e2e_viewer", { exact: true })).toBeVisible();
    await assertNoHorizontalOverflow("Impostazioni");
  });
});
