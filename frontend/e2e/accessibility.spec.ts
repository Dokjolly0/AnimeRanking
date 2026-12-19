import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const VIEWER = { username: "e2e_viewer", password: "E2E-Viewer-Password-2026!" };

async function expectNoAxeViolations(page: Page, label: string) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const summary = results.violations.map((violation) => ({
    id: violation.id,
    impact: violation.impact,
    help: violation.help,
    targets: violation.nodes.map((node) => node.target.join(" ")),
  }));
  expect(summary, `Violazioni axe su ${label}: ${JSON.stringify(summary, null, 2)}`).toEqual([]);
}

test("schermate principali senza violazioni axe e navigazione da tastiera con focus visibile", async ({
  page,
}) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Accedi al tuo tracker" })).toBeVisible();
  await expectNoAxeViolations(page, "login");

  // Da tastiera: il focus parte dal logo, attraversa la navigazione e mostra un outline visibile.
  await page.goto("/login");
  await page.getByLabel("Username").fill(VIEWER.username);
  await page.getByLabel("Password").fill(VIEWER.password);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Dashboard");

  const focusTrail: string[] = [];
  for (let step = 0; step < 15 && focusTrail.length < 7; step += 1) {
    await page.keyboard.press("Tab");
    const focused = await page.evaluate(() => {
      const element = document.activeElement as HTMLElement | null;
      // In sviluppo Next monta un portal del dev tools indicator che può ricevere il focus.
      if (!element || element === document.body || element.closest("nextjs-portal")) return null;
      const style = window.getComputedStyle(element);
      return {
        tag: element.tagName.toLowerCase(),
        text: (element.textContent || element.getAttribute("aria-label") || "").trim().slice(0, 40),
        outlineWidth: style.outlineWidth,
        outlineStyle: style.outlineStyle,
        boxShadow: style.boxShadow,
      };
    });
    if (!focused) continue;
    const hasFocusRing =
      (focused.outlineStyle !== "none" && parseFloat(focused.outlineWidth) >= 1) ||
      focused.boxShadow !== "none";
    expect(
      hasFocusRing,
      `Focus non visibile su ${focused.tag} "${focused.text}" (outline=${focused.outlineStyle} ${focused.outlineWidth}, shadow=${focused.boxShadow})`,
    ).toBe(true);
    focusTrail.push(`${focused.tag}:${focused.text}`);
  }
  expect(
    focusTrail.some((entry) => entry.startsWith("a:") && entry.includes("AnimeRank")),
    `Percorso di focus inatteso: ${focusTrail.join(" -> ")}`,
  ).toBe(true);

  await page.getByRole("link", { name: "Esplora", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Esplora", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Esplora");

  await page.getByLabel("Cerca un anime nel catalogo").fill("Romance E2E");
  await page.getByRole("button", { name: "Cerca" }).click();
  await expect(page.getByRole("link", { name: /Romance E2E Uno/ })).toBeVisible();
  await expectNoAxeViolations(page, "Esplora con risultati");

  await page.getByRole("link", { name: /Romance E2E Uno/ }).click();
  await expect(page.getByRole("heading", { name: "Romance E2E Uno", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "dettaglio anime");

  await page.getByRole("link", { name: "Le mie liste", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Le mie liste", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Le mie liste");

  await page.getByRole("link", { name: "Collezioni", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Collezioni", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Collezioni");

  await page.getByRole("link", { name: "Ranking", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Ranking", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Ranking");

  await page.getByRole("link", { name: "Statistiche", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Statistiche", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Statistiche");

  await page.getByRole("link", { name: "Community", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Community", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Community");

  await page.getByRole("link", { name: "Impostazioni", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Impostazioni", level: 1 })).toBeVisible();
  await expectNoAxeViolations(page, "Impostazioni");
});
