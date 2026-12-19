# Deployment su VPS con Caddy dell'host e sottopercorso (`/anime-ranking`)

Questa guida copre un'installazione reale su una VPS che ha già **Caddy come servizio systemd** su `:80/:443` (es. `alexviolatto.dev` con altri progetti sullo stesso host) e in cui AnimeRank viene pubblicato sotto un sottopercorso, ad esempio:

```text
https://alexviolatto.dev/anime-ranking/
```

## Come funziona il sottopercorso

L'app supporta un prefisso pubblico configurabile tramite `APP_BASE_PATH` (vuoto = radice del dominio):

- **Next.js:** in build riceve `NEXT_PUBLIC_BASE_PATH` (argomento di build del Dockerfile, passato da Compose) e imposta `basePath` in `frontend/next.config.ts`. Link, router, asset `/_next/*` e pagina `/anime-ranking/healthz` sono generati sotto il prefisso. Il client OpenAPI e le `fetch` dirette (auth/CSRF, export/import, invito) usano gli helper in `frontend/src/lib/base-path.ts`.
- **Django:** in `config.settings.prod`, se `APP_BASE_PATH` è impostato, vengono attivati `FORCE_SCRIPT_NAME` e `STATIC_URL=<prefisso>/static/`; `CSRF_TRUSTED_ORIGINS` viene derivato come origine (`schema://host`) da `APP_BASE_URL` anche quando quest'ultimo contiene un percorso. `APP_BASE_URL` resta l'URL pubblico completo, usato tra l'altro dal redirect del login Admin.
- **Caddy dell'host:** inoltra `web` **senza** rimuovere il prefisso (Next lo conosce) e inoltra `api`/`admin`/`static` **rimuovendo** `/anime-ranking` prima di raggiungere Gunicorn. I cookie di produzione `__Host-*` hanno `Path=/`, quindi restano validi e non interferiscono con gli altri progetti del dominio.

## File nel repository

- `compose.vps.yaml`: override per Caddy dell'host. Esclude il servizio `caddy` del progetto (profilo `internal-caddy` non attivo) e pubblica `api` e `web` solo su loopback, su porte dedicate (`API_HOST_PORT=10010`, `WEB_HOST_PORT=10011` di default, sovrascrivibili in `.env`).
- `.env.example`: documenta `APP_BASE_PATH` e `NEXT_PUBLIC_BASE_PATH`.

## Preparazione della VPS

Prerequisiti: Docker + plugin Compose, Caddy systemd già attivo, accesso a GitHub. Scegliere una directory dedicata (nell'esempio `/projects/AnimeRanking`, la cartella dei progetti dell'host) e porte libere verificate con `ss -ltnp` (nel repository le default sono `10010`/`10011`).

```bash
sudo git clone https://github.com/Dokjolly0/AnimeRanking.git /projects/AnimeRanking
sudo chown -R "$USER":"$USER" /projects/AnimeRanking
cd /projects/AnimeRanking
cp .env.example .env
```

Compilare `.env` con valori reali, ad esempio (generare i segreti con `openssl rand -base64 48` e una password URL-safe per Postgres):

```dotenv
APP_DOMAIN=alexviolatto.dev
APP_BASE_URL=https://alexviolatto.dev/anime-ranking
APP_BASE_PATH=/anime-ranking
DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_SECRET_KEY=<segreto-lungo>
DJANGO_ALLOWED_HOSTS=alexviolatto.dev,localhost,127.0.0.1
CATALOG_PROVIDER=manual
CATALOG_API_KEY=
REGISTRATION_MODE=private
LOG_LEVEL=info
POSTGRES_DB=animerank
POSTGRES_USER=animerank
POSTGRES_PASSWORD=<password-url-safe>
INTERNAL_API_URL=http://api:8000
NEXT_PUBLIC_APP_BASE_URL=https://alexviolatto.dev/anime-ranking
NEXT_PUBLIC_BASE_PATH=/anime-ranking
API_HOST_PORT=10010
WEB_HOST_PORT=10011
```

Nota: `APP_BASE_URL` e `NEXT_PUBLIC_APP_BASE_URL` devono includere il percorso; `APP_BASE_PATH` e `NEXT_PUBLIC_BASE_PATH` devono coincidere e **non** finire con `/`. Next richiede il valore di build: dopo una modifica del prefisso bisogna ricostruire l'immagine `web` (`docker compose ... up -d --build web`).

## Avvio

```bash
docker compose -f compose.yaml -f compose.vps.yaml up -d --build
docker compose -f compose.yaml -f compose.vps.yaml ps
```

Il servizio `caddy` del progetto non viene avviato; `api` e `web` restano vincolati a `127.0.0.1`. L'entrypoint di `api` esegue migrazioni e `collectstatic`, poi parte Gunicorn. Gli health check interni usano `http://127.0.0.1:8000/api/v1/health/live` (api) e `http://127.0.0.1:3000<basePath>/healthz` (web).

Per comandi successivi conviene creare un alias o usare sempre `docker compose -f compose.yaml -f compose.vps.yaml ...`.

## Configurazione Caddy dell'host

Aggiungere il blocco `alexviolatto.dev` (o modificarlo se esiste già) mantenendo le altre sezioni del file e il routing del portfolio su `127.0.0.1:8080`. Esempio completo del blocco con header differenziati: il portfolio conserva la CSP restrittiva, mentre l'app AnimeRank ha una CSP compatibile con Next (script inline di idratazione) e Django Admin. Fare prima una copia di backup di `/etc/caddy/Caddyfile`.

```caddyfile
alexviolatto.dev {
	route {
		handle /anime-ranking/api/* {
			uri strip_prefix /anime-ranking
			header {
				Strict-Transport-Security "max-age=31536000; includeSubDomains"
				X-Content-Type-Options "nosniff"
				Referrer-Policy "strict-origin-when-cross-origin"
				-Server
			}
			reverse_proxy 127.0.0.1:10010
		}

		handle /anime-ranking/admin/* {
			uri strip_prefix /anime-ranking
			header {
				Strict-Transport-Security "max-age=31536000; includeSubDomains"
				X-Content-Type-Options "nosniff"
				Referrer-Policy "strict-origin-when-cross-origin"
				-Server
			}
			reverse_proxy 127.0.0.1:10010
		}

		handle /anime-ranking/static/* {
			uri strip_prefix /anime-ranking
			header {
				Strict-Transport-Security "max-age=31536000; includeSubDomains"
				X-Content-Type-Options "nosniff"
				Referrer-Policy "strict-origin-when-cross-origin"
				-Server
			}
			reverse_proxy 127.0.0.1:10010
		}

		handle /anime-ranking {
			redir * /anime-ranking/ 308
		}

		handle /anime-ranking/* {
			header {
				Strict-Transport-Security "max-age=31536000; includeSubDomains"
				Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
				X-Content-Type-Options "nosniff"
				Referrer-Policy "strict-origin-when-cross-origin"
				X-Frame-Options "DENY"
				Permissions-Policy "camera=(), microphone=(), geolocation=()"
				-Server
			}
			reverse_proxy 127.0.0.1:10011
		}

		handle {
			header {
				Strict-Transport-Security "max-age=31536000; includeSubDomains"
				Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
				X-Content-Type-Options "nosniff"
				Referrer-Policy "strict-origin-when-cross-origin"
				X-Frame-Options "DENY"
				Permissions-Policy "camera=(), microphone=(), geolocation=()"
				-Server
			}
			reverse_proxy 127.0.0.1:8080
		}
	}
}
```

Dopo la modifica:

```bash
sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak-$(date +%Y%m%d-%H%M%S)
# modificare /etc/caddy/Caddyfile
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemctl reload caddy
```

Verificare che il portfolio su `https://alexviolatto.dev/` risponda ancora e che l'app risponda su `https://alexviolatto.dev/anime-ranking/`.

## Primo Super Admin e verifica

```bash
cd /projects/AnimeRanking
docker compose -f compose.yaml -f compose.vps.yaml exec api python manage.py bootstrap_admin --username <admin> --email <email>
```

(il comando chiede la password in modo interattivo; in alternativa supporta la variabile d'ambiente `BOOTSTRAP_ADMIN_PASSWORD`).

Verifiche rapide:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://alexviolatto.dev/anime-ranking/api/v1/health/live
curl -sS -o /dev/null -w '%{http_code}\n' https://alexviolatto.dev/anime-ranking/api/v1/health/ready
curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' https://alexviolatto.dev/anime-ranking/admin/
curl -sS -o /dev/null -w '%{http_code}\n' https://alexviolatto.dev/anime-ranking/login
```

`/anime-ranking/admin/` senza sessione deve redirigere al login dell'app (`https://alexviolatto.dev/anime-ranking/login?next=...`); dopo il login con MFA l'accesso ad Admin avviene tramite navigazione completa del browser sotto `/anime-ranking/admin/`.

## Backup, aggiornamenti e troubleshooting

- **Aggiornamenti:** `git pull --ff-only`, poi `docker compose -f compose.yaml -f compose.vps.yaml up -d --build`; le migrazioni sono eseguite dall'entrypoint di `api`. Eseguire un backup prima dei rilasci con modifiche allo schema (`docs/operations/backup.md`).
- **Backup/restore-check:** registrare gli esiti con `docker compose -f compose.yaml -f compose.vps.yaml exec api python manage.py record_ops_status ...` per vederli nella dashboard `/admin/`.
- **404 su `/anime-ranking/_next/...`:** verificare che la richiesta arrivi a `web` (porta `WEB_HOST_PORT`) **con** il prefisso `/anime-ranking` e che l'immagine `web` sia stata ricostruita con `NEXT_PUBLIC_BASE_PATH=/anime-ranking`.
- **CSRF 403:** controllare che `APP_BASE_URL` includa `https://alexviolatto.dev/anime-ranking` e che il browser stia usando lo stesso dominio/HTTPS; `CSRF_TRUSTED_ORIGINS` viene derivato automaticamente come `https://alexviolatto.dev`.
- **Login Admin che torna alla home:** verificare che il `next` generato da Django sia `/anime-ranking/admin/...` e che il login dell'app lo apra con navigazione completa (gestito in `frontend/src/app/login/page.tsx`).
- **Conflitto porte all'avvio:** controllare `ss -ltnp | grep -E ':(10010|10011) '` e cambiare `API_HOST_PORT`/`WEB_HOST_PORT` in `.env` e nel Caddyfile dell'host.
