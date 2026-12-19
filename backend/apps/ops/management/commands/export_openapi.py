from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from api.v1 import api


class Command(BaseCommand):
    help = "Genera lo schema OpenAPI deterministico in backend/openapi.json."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--output",
            default=str(settings.BASE_DIR / "openapi.json"),
            help="Percorso del file di output (default backend/openapi.json).",
        )

    def handle(self, *args, **options) -> None:
        schema = api.get_openapi_schema()
        content = json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        output = Path(options["output"])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8", newline="\n")
        self.stdout.write(self.style.SUCCESS(f"OpenAPI esportato in {output}"))
