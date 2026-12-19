"""Validazione leggera di documentazione e registro ADR.

Test eseguibili con la sola libreria standard:
    python -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ADR_DIR = DOCS / "adr"
ADR_INDEX = ADR_DIR / "README.md"

ADR_INDEX_ROW = re.compile(
    r"^\|\s*\[(\d{4})\]\(([^)]+)\)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$"
)
MD_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
ANCHOR_ONLY = re.compile(r"^#")


class DocumentationTests(unittest.TestCase):
    def test_plan_exists_and_has_version(self) -> None:
        plan = (ROOT / "plan.md").read_text(encoding="utf-8")
        self.assertIn("# AnimeRank", plan)
        self.assertRegex(plan, r"\*\*Versione del documento:\*\*\s*1\.2")

    def test_required_docs_exist(self) -> None:
        for relative in (
            "README.md",
            "adr/README.md",
            "adr/0000-template.md",
        ):
            self.assertTrue((DOCS / relative).is_file(), relative)

    def test_adr_index_matches_files_and_statuses(self) -> None:
        index_text = ADR_INDEX.read_text(encoding="utf-8")
        rows = [m.groups() for m in map(ADR_INDEX_ROW.match, index_text.splitlines()) if m]
        self.assertGreaterEqual(len(rows), 6, "L'indice ADR deve elencare gli ADR")

        indexed_files = set()
        for number, filename, title, status, date in rows:
            self.assertRegex(number, r"^\d{4}$")
            self.assertRegex(date, r"^\d{4}-\d{2}-\d{2}$")
            path = ADR_DIR / filename
            self.assertTrue(path.is_file(), f"ADR indicizzato mancante: {filename}")
            indexed_files.add(filename)

            text = path.read_text(encoding="utf-8")
            heading = re.search(r"^# ADR-(\d{4}) — (.+)$", text, re.MULTILINE)
            self.assertIsNotNone(heading, f"Heading ADR mancante in {filename}")
            self.assertEqual(heading.group(1), number, filename)
            self.assertEqual(
                heading.group(2).strip(), title, f"Titolo indice diverso dal file {filename}"
            )

            status_line = re.search(r"^- \*\*Stato:\*\* (.+)$", text, re.MULTILINE)
            self.assertIsNotNone(status_line, f"Stato mancante in {filename}")
            self.assertEqual(
                status_line.group(1).strip(), status, f"Stato indice diverso dal file {filename}"
            )
            date_line = re.search(r"^- \*\*Data:\*\* (.+)$", text, re.MULTILINE)
            self.assertIsNotNone(date_line, f"Data mancante in {filename}")
            self.assertEqual(date_line.group(1).strip(), date, filename)

        actual_files = {
            p.name
            for p in ADR_DIR.glob("[0-9][0-9][0-9][0-9]-*.md")
            if not p.name.startswith("0000-")
        }
        self.assertEqual(actual_files, indexed_files, "ADR non indicizzati o indicizzati ma assenti")

    def test_adr_sections(self) -> None:
        required = ("## Contesto", "## Decisione", "## Conseguenze", "## Verifica")
        for path in sorted(ADR_DIR.glob("[0-9][0-9][0-9][0-9]-*.md")):
            if path.name.startswith("0000-"):
                continue
            text = path.read_text(encoding="utf-8")
            for section in required:
                self.assertIn(section, text, f"{path.name}: manca {section}")

    def test_relative_markdown_links_resolve(self) -> None:
        markdown_files = [ROOT / "plan.md", *sorted(DOCS.rglob("*.md"))]
        for md_file in markdown_files:
            text = md_file.read_text(encoding="utf-8")
            for target in MD_LINK.findall(text):
                if target.startswith(("http://", "https://", "mailto:")) or ANCHOR_ONLY.match(target):
                    continue
                path_part = unquote(target.split("#", 1)[0])
                if not path_part:
                    continue
                resolved = (md_file.parent / path_part).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Link relativo non risolto in {md_file.relative_to(ROOT)}: {target}",
                )


if __name__ == "__main__":
    unittest.main()
