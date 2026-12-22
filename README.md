# KigaliWacu Newsroom

A responsive Django digital newspaper for Rwanda and beyond: a public news site
for readers and an editorial dashboard for journalists by Ndacyayisenga Olivier.

## Features

**For readers**
- Days left until the deadline on stories that name one, and a WhatsApp group link
- Homepage with a top story, latest news and a "Most read" ranking
- Article pages with reading time, related stories and share buttons (WhatsApp, X, Facebook, copy link)
- Category pages and search, both paginated
- Newsletter sign-up, with a personal unsubscribe link for every subscriber
- Works on phones, tablets and desktops; keyboard- and screen-reader-friendly

**For editors** (Django admin at `/admin/`)
- Dashboard home: key figures, most read stories, deadlines coming up, and live stories that need attention
  (deadlines are read from titles and summaries, e.g. "Deadline: 31 December 2026")
- Write articles with an image, caption, category, SEO title and description
- Draft, publish or **schedule** a story by setting a future publish time
- Feature a story as the homepage top story
- Publish or unpublish many stories at once
- Manage categories and their menu order, and newsletter subscribers

**Behind the scenes**
- SEO: sitemap, `robots.txt`, canonical links and social-media preview tags
- Security: secrets from environment variables, HTTPS and secure cookies in
  production, CSRF protection, safe redirects, image type and size checks,
  rate-limited newsletter sign-ups
- Reads counted once per visitor, so refreshing doesn't inflate "Most read"
- 54 automated tests

## Tech

Python 3.10+ · Django 5.2 · SQLite (development) · PostgreSQL (production) ·
WhiteNoise · Gunicorn

## Run it on Windows

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Open `.env` and replace `SECRET_KEY` with a random value. You can generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Then create the database and an editor account, and start the server:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

- Newspaper: http://127.0.0.1:8000/
- Editorial dashboard: http://127.0.0.1:8000/admin/

Want sample content to look at? Run `python manage.py seed_demo` on your own
computer. It adds 5 categories and 9 placeholder stories, all titled "Sample: …".
Never run it on a live site.

## Publishing your first article

1. Sign in at `/admin/`.
2. Add a **Category** (for example Rwanda, Business, Sport).
3. Add an **Article**: title, summary, body, category. The author defaults to you.
4. Upload a featured image if you have one (JPG, PNG or WebP, up to 5 MB).
5. Set **Status** to *Published* and save.
   - Leave **Published at** empty to publish immediately.
   - Set a future date and time to schedule the story; it appears automatically at that time.

Draft and scheduled stories never appear on the public site, in search or in the sitemap.

## Tests

```powershell
python manage.py test
```

## Configuration

All settings come from environment variables (or `.env` on your computer).
See [`.env.example`](.env.example) for the full list with explanations.

| Variable | What it does |
|---|---|
| `SECRET_KEY` | Required when `DEBUG=False`. The site refuses to start without it. |
| `DEBUG` | `True` only on your own computer. Defaults to `False`. |
| `ALLOWED_HOSTS` | Your domain name(s), comma-separated |
| `CSRF_TRUSTED_ORIGINS` | Your full HTTPS address, e.g. `https://kigaliwacu.example.com` |
| `SITE_URL` | Public address, used in share links and SEO tags |
| `DATABASE_URL` | PostgreSQL address; empty means SQLite |
| `WHATSAPP_GROUP_URL` | WhatsApp group invitation link; empty hides it |
| `SERVE_MEDIA` | Let Django serve uploaded images (see "Uploaded images" below) |

## Deploying

On any host (Render, Railway, PythonAnywhere, a VPS) me @nceeolivier-code used Pythonanywhere it up to you:

1. Set the environment variables above, with `DEBUG=False`.
2. Build:
   ```bash
   pip install -r requirements.txt
   python manage.py collectstatic --noinput
   python manage.py migrate
   ```
3. Start: `gunicorn config.wsgi`
4. Create an editor account: `python manage.py createsuperuser`

Check your settings before launch with:

```bash
python manage.py check --deploy
```

The only warning it should show is `SECURE_HSTS_PRELOAD`. That one is opt-in;
leave it off unless you mean to submit your domain to browsers' HTTPS preload list.

**Uploaded images.** Static files (CSS) are served by WhiteNoise. Uploaded
article images are not. Either let your host serve the `media/` folder (PythonAnywhere's
static files mapping, or Nginx on a VPS), or set `SERVE_MEDIA=True` for a small site.
On hosts with temporary disks (Render, Railway, Heroku), uploads are lost on every
deploy, so use a persistent disk or a cloud storage service.

## Publishing on GitHub

```powershell
git init
git add .
git status
```

Check that `.env`, `db.sqlite3`, `media/` and `.venv/` are **not** listed, then:

```powershell
git commit -m "Build KigaliWacu digital newspaper"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

## Before a public launch

This is a solid foundation, not a finished newsroom. Before launch, also set up:
database backups, email delivery for the newsletter (sending newsletters isn't
built in yet; subscribers are collected in the dashboard), monitoring, and your
editorial and corrections policies by Ndacyayisenga Olivier.
