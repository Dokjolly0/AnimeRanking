"""Verifiche statiche dei file di deployment (senza richiedere Docker attivo)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


class DeploymentFilesTests(unittest.TestCase):
    def test_required_deployment_files_exist(self) -> None:
        for relative in (
            "compose.yaml",
            "compose.vps.yaml",
            "Caddyfile",
            ".env.example",
            "backend/Dockerfile",
            "backend/docker-entrypoint.sh",
            "backend/.dockerignore",
            "frontend/Dockerfile",
            "frontend/.dockerignore",
            "docs/development/deployment.md",
            "frontend/src/app/healthz/route.ts",
        ):
            self.assertTrue((ROOT / relative).is_file(), relative)

    def test_compose_services_and_exposure(self) -> None:
        compose = read("compose.yaml")
        for service in ("caddy:", "api:", "web:", "db:"):
            self.assertIn(f"  {service}", compose, f"Servizio mancante: {service}")
        self.assertNotIn("worker:", compose)

        # Solo caddy pubblica porte.
        blocks = re.split(r"\n  (?=\w+:)", compose)
        by_name = {block.split(":", 1)[0].strip(): block for block in blocks if ":" in block}
        self.assertIn("ports:", by_name["caddy"])
        for internal in ("api", "web", "db"):
            self.assertNotIn("\n    ports:", by_name[internal], f"{internal} non deve pubblicare porte")

        self.assertIn("config.settings.prod", compose)
        self.assertIn("INTERNAL_API_URL", compose)
        self.assertIn("healthcheck:", compose)
        self.assertIn(":?Imposta POSTGRES_PASSWORD", compose)

    def test_caddyfile_routes_same_origin(self) -> None:
        caddy = read("Caddyfile")
        for route in ("/api/*", "/admin/*", "/static/*"):
            self.assertIn(f"handle {route}", caddy)
        self.assertEqual(caddy.count("reverse_proxy api:8000"), 3)
        self.assertEqual(caddy.count("reverse_proxy web:3000"), 1)
        self.assertIn("APP_DOMAIN", caddy)
        self.assertIn("X-Content-Type-Options", caddy)

    def test_backend_dockerfile_non_root_and_entrypoint(self) -> None:
        dockerfile = read("backend/Dockerfile")
        self.assertIn("USER app", dockerfile)
        self.assertIn('ENTRYPOINT ["/app/docker-entrypoint.sh"]', dockerfile)
        self.assertIn('CMD ["gunicorn"', dockerfile)
        entrypoint = read("backend/docker-entrypoint.sh")
        self.assertIn("python manage.py migrate --noinput", entrypoint)
        self.assertIn("python manage.py collectstatic --noinput", entrypoint)
        self.assertIn('exec "$@"', entrypoint)
        self.assertIn("gunicorn", read("backend/pyproject.toml"))

    def test_frontend_dockerfile_standalone_non_root(self) -> None:
        dockerfile = read("frontend/Dockerfile")
        self.assertIn("USER nextjs", dockerfile)
        self.assertIn(".next/standalone", dockerfile)
        self.assertIn('CMD ["node", "server.js"]', dockerfile)
        self.assertIn('output: "standalone"', read("frontend/next.config.ts"))

    def test_env_example_has_no_real_secrets(self) -> None:
        env = read(".env.example")
        for required in (
            "APP_DOMAIN=",
            "APP_BASE_URL=",
            "APP_BASE_PATH=",
            "DJANGO_SECRET_KEY=",
            "DJANGO_ALLOWED_HOSTS=",
            "POSTGRES_DB=",
            "POSTGRES_USER=",
            "POSTGRES_PASSWORD=",
            "CATALOG_API_KEY=",
            "INTERNAL_API_URL=",
            "NEXT_PUBLIC_APP_BASE_URL=",
            "NEXT_PUBLIC_BASE_PATH=",
        ):
            self.assertIn(required, env, f"Variabile mancante in .env.example: {required}")

        for sensitive in ("DJANGO_SECRET_KEY", "POSTGRES_PASSWORD", "CATALOG_API_KEY"):
            line = next(
                (ln for ln in env.splitlines() if ln.startswith(f"{sensitive}=")), None
            )
            self.assertIsNotNone(line, sensitive)
            self.assertEqual(line.strip(), f"{sensitive}=", f"{sensitive} deve essere vuota")

    def test_vps_override_uses_host_caddy_and_loopback_ports(self) -> None:
        override = read("compose.vps.yaml")
        self.assertIn('profiles: ["internal-caddy"]', override)
        self.assertIn("127.0.0.1:${API_HOST_PORT:-10010}:8000", override)
        self.assertIn("127.0.0.1:${WEB_HOST_PORT:-10011}:3000", override)
        self.assertIn("NEXT_PUBLIC_BASE_PATH", read("frontend/Dockerfile"))
        self.assertIn("NEXT_PUBLIC_BASE_PATH", read("compose.yaml"))
        self.assertIn("APP_BASE_PATH", read(".env.example"))
        self.assertIn("FORCE_SCRIPT_NAME", read("backend/config/settings/prod.py"))

    def test_frontend_health_route_is_minimal(self) -> None:
        route = read("frontend/src/app/healthz/route.ts")
        self.assertIn("export function GET()", route)
        self.assertIn('Response.json({ status: "ok" })', route)
        self.assertNotIn("dynamic", route)


if __name__ == "__main__":
    unittest.main()
