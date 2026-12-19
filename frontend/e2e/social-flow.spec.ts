import { expect, test, type Page } from "@playwright/test";

const OWNER = { username: "e2e_owner", password: "E2E-Owner-Password-2026!" };
const NEW_USER = {
  username: "e2e_nuovo",
  displayName: "Nuovo E2E",
  email: "e2e_nuovo@example.com",
  password: "Nuova-Password-E2E-2026!",
};

async function login(page: Page, username: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
}

test("v0.4: invito monouso, registrazione, ricerca profili, amicizia, privacy e blocco", async ({
  browser,
  page: ownerPage,
}) => {
  // Owner: login, crea un invito dalla Community e imposta privacy/searcabilità.
  await login(ownerPage, OWNER.username, OWNER.password);
  await ownerPage.getByRole("link", { name: "Community", exact: true }).click();
  await expect(ownerPage.getByRole("heading", { name: "Community", level: 1 })).toBeVisible();
  await expect(ownerPage.getByRole("heading", { name: "Inviti" })).toBeVisible();
  await ownerPage.getByRole("button", { name: "Crea invito" }).click();
  await expect(
    ownerPage.getByRole("status").filter({ hasText: "Invito creato" }),
  ).toBeVisible();
  const token = await ownerPage.locator("#created-invite-token").inputValue();
  expect(token.length).toBeGreaterThan(20);

  await ownerPage.getByRole("link", { name: "Impostazioni", exact: true }).click();
  await expect(
    ownerPage.getByRole("heading", { name: "Privacy e condivisione" }),
  ).toBeVisible();
  await ownerPage.getByRole("combobox", { name: "Profilo", exact: true }).selectOption("FRIENDS");
  await ownerPage
    .getByRole("combobox", { name: "Statistiche", exact: true })
    .selectOption("FRIENDS");
  await ownerPage.getByRole("checkbox", { name: /Rendimi ricercabile/ }).check();
  await ownerPage.getByRole("button", { name: "Salva privacy" }).click();
  await expect(
    ownerPage.getByRole("status").filter({ hasText: "Impostazioni privacy salvate." }),
  ).toBeVisible();

  // Nuovo contesto browser: riscatto invito dalla pagina /register?invite=...
  const inviteeContext = await browser.newContext();
  const inviteePage = await inviteeContext.newPage();
  await inviteePage.goto(`/register?invite=${encodeURIComponent(token)}`);
  await expect(
    inviteePage.getByRole("heading", { name: "Crea il tuo account con invito" }),
  ).toBeVisible();
  await expect(inviteePage.getByLabel("Codice invito")).toHaveValue(token);
  await inviteePage.getByLabel("Username").fill(NEW_USER.username);
  await inviteePage.getByLabel("Nome visualizzato (facoltativo)").fill(NEW_USER.displayName);
  await inviteePage.getByLabel("Email").fill(NEW_USER.email);
  await inviteePage.getByLabel("Password").fill(NEW_USER.password);
  await inviteePage.getByRole("button", { name: "Crea account" }).click();
  await expect(
    inviteePage.getByRole("status").filter({ hasText: `Account «${NEW_USER.username}» creato` }),
  ).toBeVisible();

  // Lo stesso token non è riutilizzabile.
  const reuseContext = await browser.newContext();
  const reusePage = await reuseContext.newPage();
  await reusePage.goto(`/register?invite=${encodeURIComponent(token)}`);
  await reusePage.getByLabel("Username").fill("e2e_bis");
  await reusePage.getByLabel("Email").fill("e2e_bis@example.com");
  await reusePage.getByLabel("Password").fill(NEW_USER.password);
  await reusePage.getByRole("button", { name: "Crea account" }).click();
  await expect(
    reusePage.getByRole("alert").filter({ hasText: "Invito non valido o scaduto." }),
  ).toBeVisible();
  await reuseContext.close();

  await inviteePage.goto("/login");
  await inviteePage.getByLabel("Username").fill(NEW_USER.username);
  await inviteePage.getByLabel("Password").fill(NEW_USER.password);
  await inviteePage.getByRole("button", { name: "Accedi" }).click();
  await expect(inviteePage.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
  // Utente ordinario: nessuna sezione Inviti nella Community.
  await inviteePage.getByRole("link", { name: "Community", exact: true }).click();
  await expect(inviteePage.getByRole("heading", { name: "Community", level: 1 })).toBeVisible();
  await expect(inviteePage.getByRole("heading", { name: "Inviti" })).toHaveCount(0);

  // Ricerca profili (owner è ricercabile) e richiesta di amicizia.
  await inviteePage.getByLabel("Username o nome visualizzato").fill("e2e_owner");
  await inviteePage.getByRole("button", { name: "Cerca profili" }).click();
  const searchResult = inviteePage
    .getByRole("listitem")
    .filter({ hasText: "@e2e_owner" })
    .getByRole("button", { name: "Chiedi amicizia" });
  await expect(searchResult).toBeVisible();
  await searchResult.click();
  await expect(
    inviteePage.getByRole("status").filter({ hasText: "Richiesta di amicizia inviata a @e2e_owner." }),
  ).toBeVisible();

  // Richiesta pendente non concede accesso al profilo FRIENDS.
  await inviteePage.goto("/users/e2e_owner");
  await expect(
    inviteePage.getByRole("heading", { name: "Profilo non disponibile" }),
  ).toBeVisible();

  // Owner accetta la richiesta.
  await ownerPage.getByRole("link", { name: "Community", exact: true }).click();
  const incomingSection = ownerPage.locator('section[aria-labelledby="titolo-richieste"]');
  await expect(incomingSection).toContainText(`@${NEW_USER.username}`);
  await incomingSection.getByRole("button", { name: "Accetta" }).click();
  await expect(ownerPage.getByRole("status").filter({ hasText: "Richiesta accettata." })).toBeVisible();
  await expect(
    ownerPage.locator('section[aria-labelledby="titolo-amici"]'),
  ).toContainText(`@${NEW_USER.username}`);

  // Ora l'amico vede profilo e sezione statistiche (FRIENDS), ma non watchlist/recensioni (PRIVATE).
  await inviteePage.goto("/users/e2e_owner");
  await expect(inviteePage.getByRole("heading", { name: "E2E Owner", level: 1 })).toBeVisible();
  await expect(inviteePage.getByText("Siete amici")).toBeVisible();
  await expect(
    inviteePage.getByRole("heading", { name: "Statistiche condivise" }),
  ).toBeVisible();
  await expect(inviteePage.getByRole("heading", { name: "Watchlist (0)" })).toHaveCount(0);

  // v0.5: il nuovo utente condivide voti e recensione con gli amici e valuta un anime.
  await inviteePage.getByRole("link", { name: "Impostazioni", exact: true }).click();
  await expect(
    inviteePage.getByRole("heading", { name: "Privacy e condivisione" }),
  ).toBeVisible();
  await inviteePage
    .getByRole("combobox", { name: "Profilo", exact: true })
    .selectOption("FRIENDS");
  await inviteePage
    .getByRole("combobox", { name: "Voti individuali", exact: true })
    .selectOption("FRIENDS");
  await inviteePage
    .getByRole("combobox", { name: "Recensioni", exact: true })
    .selectOption("FRIENDS");
  await inviteePage.getByRole("button", { name: "Salva privacy" }).click();
  await expect(
    inviteePage.getByRole("status").filter({ hasText: "Impostazioni privacy salvate." }),
  ).toBeVisible();

  await inviteePage.getByRole("link", { name: "Esplora", exact: true }).click();
  await inviteePage.getByLabel("Cerca un anime nel catalogo").fill("Romance E2E");
  await inviteePage.getByRole("button", { name: "Cerca" }).click();
  await inviteePage.getByRole("link", { name: /Romance E2E Uno/ }).click();
  await expect(
    inviteePage.getByRole("heading", { name: "Romance E2E Uno", level: 1 }),
  ).toBeVisible();
  await inviteePage.getByRole("button", { name: "Aggiungi alla watchlist" }).click();
  await expect(inviteePage.getByText("Aggiunto alla watchlist come «Da guardare».")).toBeVisible();
  await inviteePage.locator("#library-vote").fill("8,0");
  await inviteePage.getByRole("button", { name: "Salva voto" }).click();
  await expect(inviteePage.getByText("Voto attuale: 8,0")).toBeVisible();
  await inviteePage.locator("#review-body").fill("Recensione amico E2E");
  await inviteePage.getByLabel("Visibilità recensione").selectOption("FRIENDS");
  await inviteePage.getByRole("button", { name: "Salva recensione" }).click();
  await expect(
    inviteePage.getByRole("status").filter({ hasText: "Recensione salvata." }),
  ).toBeVisible();

  // Owner vede il ranking amici, i voti degli amici nella scheda anime e la community non attiva.
  await ownerPage.getByRole("link", { name: "Ranking", exact: true }).click();
  await ownerPage.getByLabel("Sorgente").selectOption("friends");
  await ownerPage.getByRole("button", { name: "Mostra ranking" }).click();
  await expect(ownerPage.getByRole("heading", { name: "Ranking amici" })).toBeVisible();
  await expect(ownerPage.getByText("friends-ratings:visible-friends")).toBeVisible();
  await expect(ownerPage.getByRole("link", { name: "Romance E2E Uno" })).toBeVisible();
  await expect(ownerPage.getByText("1 amico").first()).toBeVisible();
  await expect(ownerPage.getByText("8,0", { exact: true }).first()).toBeVisible();

  await ownerPage.getByRole("link", { name: "Romance E2E Uno" }).click();
  await expect(ownerPage.getByRole("heading", { name: "Romance E2E Uno", level: 1 })).toBeVisible();
  const ratingAside = ownerPage.locator('aside[aria-labelledby="titolo-voto-esterno"]');
  await expect(ratingAside.getByRole("heading", { name: "Voti degli amici" })).toBeVisible();
  await expect(ratingAside.getByRole("listitem").filter({ hasText: "Nuovo E2E" })).toContainText(
    "8,0",
  );
  await expect(ratingAside.getByText("Community interna non attiva.")).toBeVisible();

  // Profilo dell'amico: recensione visibile, confronto voti e segnalazione.
  await ownerPage.goto("/users/e2e_nuovo");
  await expect(ownerPage.getByRole("heading", { name: "Nuovo E2E", level: 1 })).toBeVisible();
  await expect(ownerPage.getByText("Siete amici")).toBeVisible();
  await expect(ownerPage.getByText("Recensione amico E2E")).toBeVisible();
  await ownerPage.getByText("Segnala recensione").click();
  await ownerPage.getByLabel("Motivo della segnalazione").fill("Motivo di test E2E");
  await ownerPage.getByRole("button", { name: "Invia segnalazione" }).click();
  await expect(
    ownerPage.getByRole("status").filter({ hasText: "Segnalazione inviata." }),
  ).toBeVisible();
  await ownerPage.getByRole("button", { name: "Confronta i vostri voti" }).click();
  await expect(
    ownerPage.getByRole("heading", { name: "Confronto con @e2e_nuovo" }),
  ).toBeVisible();
  await expect(ownerPage.getByText("Nessun titolo valutato da entrambi.")).toBeVisible();

  // Owner torna alla Community e blocca l'amico: amicizia e visibilità revocate subito.
  await ownerPage.goto("/community");
  await expect(ownerPage.getByRole("heading", { name: "Community", level: 1 })).toBeVisible();
  const friendsSection = ownerPage.locator('section[aria-labelledby="titolo-amici"]');
  await friendsSection
    .getByRole("listitem")
    .filter({ hasText: `@${NEW_USER.username}` })
    .getByRole("button", { name: "Blocca" })
    .click();
  await expect(
    ownerPage.getByRole("status").filter({ hasText: `Utente @${NEW_USER.username} bloccato` }),
  ).toBeVisible();
  await expect(friendsSection).toContainText("Non hai ancora amici accettati");
  await expect(
    ownerPage.locator('section[aria-labelledby="titolo-blocchi"]'),
  ).toContainText(`@${NEW_USER.username}`);

  await inviteePage.goto("/users/e2e_owner");
  await expect(
    inviteePage.getByRole("heading", { name: "Profilo non disponibile" }),
  ).toBeVisible();
  await inviteePage.getByRole("link", { name: "Community", exact: true }).click();
  await inviteePage.getByLabel("Username o nome visualizzato").fill("e2e_owner");
  await inviteePage.getByRole("button", { name: "Cerca profili" }).click();
  await expect(inviteePage.getByText("Nessun profilo ricercabile trovato.")).toBeVisible();

  await inviteeContext.close();
});
