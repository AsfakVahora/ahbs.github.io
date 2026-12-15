# Deploying Hall Booking Manager

Pick ONE: **A. Docker on a VPS** (easiest) - **B. Ubuntu VPS without Docker** - **C. Render / Railway**.
All of them need: a domain name (for HTTPS), PostgreSQL, and a long random `SECRET_KEY`.
HTTPS is **required** for "Install app" on phones and for secure cookies.

Generate a secret key:  `python -c "import secrets; print(secrets.token_urlsafe(64))"`

## 0. Settings that matter (`.env`)
| Variable | Example | Meaning |
|---|---|---|
| `SECRET_KEY` | 64 random chars | **required** in production (the app refuses to start without it) |
| `DEBUG` | `False` | never `True` on a public server |
| `ALLOWED_HOSTS` | `hall.example.com` | your domain(s), comma separated |
| `CSRF_TRUSTED_ORIGINS` | `https://hall.example.com` | same, with `https://` |
| `DATABASE_URL` | `postgres://user:pass@host:5432/hallbooking` | add `?sslmode=require` for managed databases |
| `SECURE_SSL_REDIRECT` | `True` | redirect http -> https (keep `False` only until HTTPS works) |
| `EMAIL_*` | see `.env.example` | for "Forgot password" mails (Gmail needs an App password) |

---
## A. Docker on a VPS (Ubuntu 22.04 / 24.04)
```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git nginx certbot python3-certbot-nginx
# copy the project to /srv/hallbooking (git clone or unzip), then:
cd /srv/hallbooking
cp .env.example .env && nano .env                 # fill SECRET_KEY, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, EMAIL_*
echo "DB_PASSWORD=$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')" >> .env
sudo docker compose up --build -d
sudo docker compose exec web python manage.py createsuperuser   # this user becomes the Owner
```
The app listens on port 8000. Put nginx + HTTPS in front (use `deploy/nginx.conf`, but `proxy_pass http://127.0.0.1:8000`):
```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/hallbooking     # edit server_name
sudo ln -s /etc/nginx/sites-available/hallbooking /etc/nginx/sites-enabled/ && sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d hall.example.com                             # free HTTPS certificate, auto-renews
echo "SECURE_SSL_REDIRECT=True" >> .env && sudo docker compose up -d
```
A `backup` container writes a JSON backup every night at 02:00 (last 30 kept) into the `backups` volume.
Update later: `git pull` (or unzip the new version over the old one) -> `sudo docker compose up --build -d` (migrations run automatically).

## B. Ubuntu VPS without Docker
```bash
sudo apt update && sudo apt install -y python3-venv python3-dev git nginx postgresql libpq-dev libpango-1.0-0 libpangoft2-1.0-0 certbot python3-certbot-nginx
sudo adduser --system --group --home /srv/hallbooking hall
sudo -u postgres psql -c "CREATE USER hall WITH PASSWORD 'CHANGE-ME';" -c "CREATE DATABASE hallbooking OWNER hall;"
# put the project in /srv/hallbooking (owner: hall), then as user hall:
cd /srv/hallbooking && python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env        # DEBUG=False, SECRET_KEY, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, DATABASE_URL=postgres://hall:CHANGE-ME@localhost:5432/hallbooking
venv/bin/python build_translations.py && venv/bin/python manage.py migrate && venv/bin/python manage.py collectstatic --noinput
venv/bin/python manage.py createsuperuser
# service + web server + HTTPS + nightly backup:
sudo cp deploy/hallbooking.service /etc/systemd/system/ && sudo systemctl enable --now hallbooking
sudo cp deploy/nginx.conf /etc/nginx/sites-available/hallbooking && sudo ln -s /etc/nginx/sites-available/hallbooking /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx && sudo certbot --nginx -d hall.example.com
sudo -u hall crontab deploy/backup.cron
```
Update: replace the code, then `venv/bin/pip install -r requirements.txt && venv/bin/python manage.py migrate && venv/bin/python manage.py collectstatic --noinput && sudo systemctl restart hallbooking`.

## C. Render / Railway (no server to manage)
* **Render:** push the project to GitHub -> *New -> Blueprint* -> choose the repo (uses `render.yaml`: Docker + PostgreSQL). After the first deploy open *Shell* and run `python manage.py createsuperuser`. Add your custom domain in *Settings* (HTTPS is automatic). Uploaded files (logo, bill photos) and `backups/` need the paid persistent disk.
* **Railway:** *New project -> Deploy from GitHub*, add the **PostgreSQL** plugin, set the variables from section 0 (`DATABASE_URL` = the plugin's value). Railway detects the `Dockerfile`. Add a *Volume* mounted at `/app/media` for uploads.
* Free tiers may sleep or delete files - for a real business use a paid plan or a VPS, and download a backup regularly.

---
## Backups - do not skip
1. **Automatic:** `python manage.py backup_db --keep 30` every night (Docker compose and `deploy/backup.cron` already do this).
2. **Copy off the server** (a server disk can die): e.g. `rclone copy /srv/hallbooking/backups remote:hall-backups` or download from *Menu -> Backup & Restore* once a week.
3. **Uploaded files** are not inside the JSON: also copy the `media/` folder (logo, hall photos, bill photos).
4. **Test a restore** once on a spare copy of the app before you need it.

## Install on a phone (PWA)
Open `https://hall.example.com` -> **Android Chrome:** menu -> *Install app* (or the *Install app* button in the app menu). **iPhone Safari:** Share -> *Add to Home Screen*.
It opens full-screen like a normal app. It needs internet (bookings live on the server); offline it shows a friendly "No internet" page.

## Troubleshooting
| Problem | Fix |
|---|---|
| `Production needs a long random SECRET_KEY` | set `SECRET_KEY` (32+ chars) in `.env` |
| `Bad Request (400)` | your domain is missing in `ALLOWED_HOSTS` |
| `CSRF verification failed` on login | set `CSRF_TRUSTED_ORIGINS=https://your-domain` and use https |
| Redirect loop | the proxy must send `X-Forwarded-Proto` (nginx config does); or set `SECURE_SSL_REDIRECT=False` until HTTPS works |
| PDF link shows "PDF engine is not available" | install pango: `apt install libpango-1.0-0 libpangoft2-1.0-0` |
| Logo / bill photo not shown | files are served by the app only to logged-in users (`/media/...`); make sure the `media/` folder is writable and persisted |
| Forgot-password mail not arriving | check `EMAIL_*`; Gmail needs 2-step verification + App password; look in spam |
| Health check | `GET /healthz` -> `{"status": "ok"}` |
