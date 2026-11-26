# Mini CMS — Design a Content API (OJT project)

**Live demo:** <https://mini-cms-content-api.vercel.app> · **API:** </api/pages/> · **Admin:** </admin/>

A small, beginner-friendly content API built with **Python 3 + Django + SQLite**.
It stores website pages ("About Us") that can have child pages ("Our Team",
"Careers"), serves them as **JSON**, and lets you create, edit and delete them
over HTTP with a simple key or in the Django admin.

```
SQLite (db.sqlite3)  ->  Django model (Page)  ->  serializer (dict)  ->  JSON response  ->  browser demo
```

---

## 1. Setup and run (5 commands)

```bash
cd "Mini CMS"

# 1. create an isolated Python environment
python3 -m venv .venv

# 2. install Django (4.2 LTS, works on Python 3.9+)
.venv/bin/pip install -r requirements.txt

# 3. create the SQLite tables
.venv/bin/python manage.py migrate

# 4. insert the sample pages (About Us, Our Team, Careers, ...)
.venv/bin/python manage.py load_sample_pages

# 5. start the server
.venv/bin/python manage.py runserver
```

Then open:

- Demo page: <http://127.0.0.1:8000/>
- Page list API: <http://127.0.0.1:8000/api/pages/>
- One page API: <http://127.0.0.1:8000/api/pages/2/>
- Admin: <http://127.0.0.1:8000/admin/>

On Windows the commands are the same, but use `.venv\Scripts\python` and
`.venv\Scripts\pip` instead of `.venv/bin/...`.
`load_sample_pages` is safe to run twice — it updates by title instead of
creating duplicates.

Run the tests with:

```bash
.venv/bin/python manage.py test
```

To start over with an empty database: stop the server, delete `db.sqlite3`,
then run `migrate` and `load_sample_pages` again.

---

## 2. What each file does

| File | Purpose |
| --- | --- |
| `manage.py` | Entry point for every command (`migrate`, `runserver`, `test`, ...). It just points Django at `minicms/settings.py`. |
| `minicms/settings.py` | Project configuration: installed apps, SQLite path, template folder, media folder, write key. Values that a real server must change are read from environment variables. |
| `minicms/urls.py` | Top-level routes: `/` (demo page), `/api/` (JSON API), `/admin/`, `/media/` (uploads in DEBUG). |
| `minicms/wsgi.py` | Standard hook for production web servers; you do not touch it here. |
| `pages/models.py` | The `Page` model = the one database table. `parent` makes the tree; `image` stores an upload. |
| `pages/migrations/0001_initial.py` | Generated SQL that creates the table (never edit by hand). |
| `pages/migrations/0002_page_image.py` | Adds the `image` column for uploaded files. |
| `pages/serializers.py` | Converts a `Page` object into a plain dictionary (applies `?fields=` and `?depth=`). |
| `pages/views.py` | The two API views, query-option validation, write endpoints, error responses, ETag/Last-Modified headers, and the demo-page view. |
| `pages/urls.py` | Maps `pages/` and `pages/<id>/` to the views. |
| `pages/management/commands/load_sample_pages.py` | Sample data loader. |
| `pages/admin.py` | Admin screens: add, edit, upload an image and publish pages at `/admin/`. |
| `pages/tests.py` | 40 unit tests covering data, query options, errors, caching, writing and the admin. |
| `templates/demo.html` | The HTML/CSS/JS demo that calls the API with `fetch()`. |

---

## 3. Data flow, step by step

1. **SQLite** stores rows in the table `pages_page`. A row is one page:
   `id, title, body, parent_id, image_url, image, is_published, created_at, updated_at`.
2. **The model** (`pages/models.py`) is Python's view of that table. `Page.objects.filter(...)`
   builds a `SELECT`; each result becomes a `Page` instance with attributes.
3. **The view** (`pages/views.py`) receives the request, checks the query options,
   asks the model for published pages, and calls the serializer.
4. **The serializer** (`pages/serializers.py`) copies attributes into a `dict`,
   formats dates as ISO strings, and attaches `children` (short, or nested when
   `?depth=` asks for it).
5. **The response**: `JsonResponse`/`HttpResponse` turns that dict into JSON text.
   The ETag is an MD5 hash of that text, and Last-Modified is the newest
   `updated_at` of the pages involved.
6. **The browser** (`templates/demo.html`) receives the text, calls `response.json()`,
   and builds HTML elements with `document.createElement`. User text is inserted
   with `textContent`, so page content can never inject HTML/JavaScript.

---

## 4. Reading: API reference

Both read endpoints accept only `GET`/`HEAD`. Only **published** pages are ever
returned by them.

### `GET /api/pages/`

Returns published **top-level** pages (pages without a parent), with their
children listed inside.

```json
{
  "count": 3,
  "limit": 20,
  "offset": 0,
  "next": null,
  "previous": null,
  "ordering": "id",
  "depth": 0,
  "fields": ["id", "title", "body", "parent", "image_url", "is_published", "created_at", "updated_at"],
  "parent": null,
  "q": null,
  "results": [
    {
      "id": 2,
      "title": "About Us",
      "body": "We are a small team that builds simple websites.",
      "parent": null,
      "image_url": "https://picsum.photos/seed/about/640/240",
      "is_published": true,
      "created_at": "2026-11-15T12:00:00+00:00",
      "updated_at": "2026-11-15T12:00:00+00:00",
      "children": [
        { "id": 3, "title": "Our Team" },
        { "id": 4, "title": "Careers" }
      ]
    }
  ]
}
```

`count` is the number of matching top-level pages **before** `limit`/`offset`.
`next` and `previous` are full URLs for the next slice, or `null` at the ends.

### `GET /api/pages/<id>/`

Returns a single page object in the same shape (no wrapper, no `count`).

```json
{
  "id": 2,
  "title": "About Us",
  "body": "...",
  "parent": null,
  "image_url": "...",
  "is_published": true,
  "created_at": "...",
  "updated_at": "...",
  "children": [{ "id": 3, "title": "Our Team" }]
}
```

### Query options

| Option | Example | Default | Notes |
| --- | --- | --- | --- |
| `limit` | `?limit=5` | `20` | Whole number `1`–`100`. |
| `offset` | `?offset=20` | `0` | Skips that many pages (page 2 = `limit=20&offset=20`). |
| `ordering` | `?ordering=-title` | `id` | One of `id`, `title`, `created_at`, `updated_at`. Prefix `-` for descending. |
| `fields` | `?fields=id,title,body` | all fields | Comma-separated list of the page's own fields. `children` is always included. |
| `depth` | `?depth=2` | `0` | `0` = children as `{id, title}`. `1`–`3` = children as full page objects, nested that deep. |
| `parent` | `?parent=2` | top-level pages | Lists **one page's children**. `?parent=null` is the same as leaving it out. |
| `q` | `?q=team` | *(none)* | Case-insensitive search in `title` and `body`. |

Combine them: `/api/pages/?limit=2&ordering=-title&fields=id,title`
Only the list endpoint takes `parent` and `q`.

Examples:

- `/api/pages/?parent=2` — the children of page 2 ("Our Team", "Careers")
- `/api/pages/?q=team` — pages whose title or body contains "team"
- `/api/pages/?parent=2&q=careers` — search inside one page's children
- `/api/pages/?limit=1&offset=1` — the second page of a one-per-page list
- `/api/pages/?depth=1` — each child becomes a full page object

### Read error responses

Every error is JSON with an `error` code and a human-readable `detail`:

```json
{ "error": "invalid_limit", "detail": "limit must be 1 or greater." }
```

| Status | `error` | When |
| --- | --- | --- |
| 400 | `invalid_limit` | `limit` is not a number, is `0`/negative, or is above 100. |
| 400 | `invalid_offset` | `offset` is not a number or is negative. |
| 400 | `invalid_depth` | `depth` is not a whole number from 0 to 3. |
| 400 | `invalid_ordering` | `ordering` is not one of the four allowed fields. |
| 400 | `invalid_fields` | `fields` contains an unknown name; the message lists the allowed ones. |
| 400 | `invalid_parent` | `parent` is not a page id and not `null`. |
| 404 | `not_found` | No page with that id, or the page is unpublished (also used for an unknown `parent`). |
| 405 | *(Django's own)* | A method that endpoint does not support. |

---

## 5. Writing: API reference

Writing needs one extra header, the write key:

```
X-API-Key: dev-write-key
```

The key lives in `minicms/settings.py` (`API_WRITE_KEY`) and can be changed on a
real server with the `MINICMS_WRITE_KEY` environment variable. Without the
header every write returns `403 forbidden` and nothing is saved.

| Method | URL | What it does | Success |
| --- | --- | --- | --- |
| `POST` | `/api/pages/` | Create a page. `title` is required. | `201` + the new page + `Location` |
| `PATCH` | `/api/pages/<id>/` | Change only the fields you send. | `200` + the page |
| `PUT` | `/api/pages/<id>/` | Same, but `title` is required (whole page). | `200` + the page |
| `DELETE` | `/api/pages/<id>/` | Delete the page **and its children** (CASCADE). | `204`, empty body |

Writable fields: `title`, `body`, `parent` (a page id or `null`),
`image_url` (link starting with `http://`, `https://` or `/`), and
`is_published` (`true`/`false`). Unknown fields are refused, so a typo like
`"titel"` gives an error instead of silently saving nothing.

Try it:

```bash
# create
curl -i -X POST http://127.0.0.1:8000/api/pages/ \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: dev-write-key' \
  -d '{"title":"Press","body":"News about us","parent":2}'

# edit one field
curl -i -X PATCH http://127.0.0.1:8000/api/pages/7/ \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: dev-write-key' \
  -d '{"body":"Updated text"}'

# delete
curl -i -X DELETE http://127.0.0.1:8000/api/pages/7/ \
  -H 'X-API-Key: dev-write-key'
```

Write error codes: `forbidden` (403, missing/wrong key), `not_found` (404),
`invalid_json` (400, body is not a JSON object), `invalid_field`,
`invalid_title`, `invalid_body`, `invalid_parent`, `invalid_image_url`,
`invalid_is_published` (all 400). Write responses send
`Cache-Control: no-store`, so a browser never caches a saved page.

> This is a practice API: a single shared key is easy to understand, but a real
> product would use one key per user and store only a hash of it.

---

## 6. Caching: ETag and Last-Modified

Every read `200` response includes:

```
ETag: "8f14e45fceea167a5a36dedd4bea2543"
Last-Modified: Sun, 15 Nov 2026 12:00:00 GMT
Cache-Control: public, max-age=60
```

- **ETag** is an MD5 hash of the JSON body. If the body changes, the ETag changes.
- **Last-Modified** is the newest `updated_at` among the returned pages.
- Send `If-None-Match: <etag>` (or `If-Modified-Since: <date>`) on the next request.
  If nothing changed the API answers **`304 Not Modified`** with an empty body,
  so the browser reuses its cached copy.

Try it:

```bash
curl -i http://127.0.0.1:8000/api/pages/
curl -i -H 'If-None-Match: "<etag from above>"' http://127.0.0.1:8000/api/pages/
```

---

## 7. Demo page

`http://127.0.0.1:8000/` shows a form with **limit**, **ordering**, **fields**,
**search**, **offset** and **depth** inputs, plus Previous/Next buttons that use
the `next`/`previous` links from the API. Pressing *Load pages* runs:

```js
const response = await fetch("/api/pages/?limit=20&ordering=id&offset=0");
const data = await response.json();
```

It then shows the request URL, the returned count, the offset and the response
`ETag` in the grey line, draws each page with its image, body and child list,
and displays error JSON in a red box if you type an invalid `limit` (for example `0`).

The demo is served by Django on `/`, so the request is *same-origin* and needs
no CORS headers. If you open `templates/demo.html` directly as a file, the
browser blocks the request — always go through `runserver`.

---

## 8. Demo video outline (2–3 minutes)

1. **Intro (0:00–0:15)** — "Mini CMS content API: Django + SQLite, pages with
   children, JSON out, key-protected writes." Point at the file table in §2.
2. **Database → model (0:15–0:45)** — Run `python manage.py load_sample_pages`, then
   show `pages/models.py`: the `parent` ForeignKey is what makes "Our Team" a child
   of "About Us"; `is_published` hides the draft page.
3. **API reads (0:45–1:20)** — Open `/api/pages/`, then:
   - `/api/pages/?limit=1` and `/api/pages/?limit=1&offset=1`
   - `/api/pages/?ordering=-title&fields=id,title`
   - `/api/pages/2/?depth=1` to show nested children
   - an error: `/api/pages/?limit=0` and `/api/pages/999/`
4. **Caching (1:20–1:40)** — Run the two `curl -i` commands so the class sees
   `ETag` and then `304`.
5. **Writing (1:40–2:10)** — POST a page with `X-API-Key`, then the same POST
   without the header to show `403`. PATCH the body and reload `/api/pages/`
   to show the changed `ETag`.
6. **Code walk (2:10–2:30)** — Show `pages/views.py` (`parse_options`
   validating, `json_with_cache_headers` hashing the body, `_create_page`
   checking the key) and `pages/serializers.py` (dict creation, `children`).
7. **Demo page + admin + tests (2:30–3:00)** — Change limit/offset/depth on `/`,
   press *Load pages*, open `/admin/` and upload an image, then run
   `python manage.py test` and show the 40 passing tests.

---

## 9. Editing pages in the admin

Content can be edited in Django's admin at <http://127.0.0.1:8000/admin/> too.

Create an account the first time (it asks for a name, email and password):

```bash
.venv/bin/python manage.py createsuperuser
```

Then log in and you can:

- **add** a page, pick its `parent` from a dropdown to make it a child page,
- **edit** a page's title/body/image link,
- **upload** an image file instead of using a link (saved in `media/pages/`),
- untick `is_published` to hide a page from the API without deleting it,
- search and filter the page list.

A saved change updates `updated_at`, so the API's `ETag` and `Last-Modified`
change on the next request and browsers fetch the new JSON.

---

## 10. Running it on a real server

Nothing here needs a code change — only three environment variables and two
commands:

```bash
export DJANGO_SECRET_KEY='a long random string'
export DJANGO_DEBUG=0
export DJANGO_ALLOWED_HOSTS='example.com'

.venv/bin/python manage.py collectstatic --noinput
.venv/bin/pip install gunicorn
.venv/bin/gunicorn minicms.wsgi:application --bind 0.0.0.0:8000
```

- `DEBUG=0` also switches off the automatic `/media/` route, so a real web
  server (nginx) or a storage service should serve uploaded files.
- SQLite is fine for a demo; a busy site would move to PostgreSQL by changing
  the `DATABASES` block only.
- `db.sqlite3`, `media/`, `staticfiles/` and `.env` are in `.gitignore`, so none
  of them end up on GitHub.

---

## 11. Deploying on Vercel

Vercel runs the site in a **serverless function**: no writable disk. So the one
thing that must change is the database — SQLite lives in a file, and there is no
file to write to. Everything else (the API, the demo page, the admin) is the
same code.

**What was added for Vercel** (already in this project):

| File | Why |
| --- | --- |
| `vercel.json` | Tells Vercel to run `minicms/wsgi.py` with its Python runtime and send every URL there. |
| `requirements.txt` | `whitenoise` serves the CSS/JS/admin styles, `dj-database-url` + `psycopg2-binary` connect to a hosted PostgreSQL. |
| `minicms/settings.py` | Reads `DATABASE_URL`; `SECURE_PROXY_SSL_HEADER` so the admin login works behind Vercel's HTTPS proxy. |

### Step 1 — a hosted database (free)

Create a free PostgreSQL at <https://neon.com>, copy its **connection string**
(it looks like `postgresql://user:pass@host/db?sslmode=require`). That one line
is the whole database on the server.

### Step 2 — put the code on GitHub

```bash
cd "Mini CMS"
git init
git add .
git commit -m "Mini CMS content API"
# create an empty repo on github.com, then:
git remote add origin https://github.com/YOUR-NAME/mini-cms.git
git push -u origin main
```

`db.sqlite3`, `media/`, `.venv/` and `.env` are ignored, so no data or secrets
are uploaded.

### Step 3 — import on Vercel

1. <https://vercel.com> → **Add New… → Project** → import the GitHub repo.
2. Framework preset: **Other**. Leave the build command empty.
3. **Environment Variables** — add these five:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | the Neon connection string from step 1 |
| `DJANGO_SECRET_KEY` | a long random string, e.g. output of `python3 -c "import secrets;print(secrets.token_urlsafe(50))"` |
| `DJANGO_DEBUG` | `0` |
| `DJANGO_ALLOWED_HOSTS` | `*` (or `your-project.vercel.app`) |
| `MINICMS_WRITE_KEY` | your own write key instead of `dev-write-key` |

4. Click **Deploy**.

### Step 4 — create the tables and the data (run once, from your Mac)

Vercel does not run `migrate` for you. Point your Mac at the same database and
run the usual commands:

```bash
.venv/bin/pip install psycopg2-binary
export DATABASE_URL='postgresql://...'   # the same Neon string
.venv/bin/python manage.py migrate
.venv/bin/python manage.py load_sample_pages
.venv/bin/python manage.py createsuperuser
```

Now `https://your-project.vercel.app/api/pages/` and
`https://your-project.vercel.app/admin/` work with that data.

### What does *not* work on Vercel

- **Uploaded image files.** The disk is read-only, so use the `image_url` field
  (a link) on Vercel. `image_url` works everywhere and is what the demo page shows.
- **The SQLite file.** Once `DATABASE_URL` is set, `db.sqlite3` is ignored.
- **`db.sqlite3` changes you made locally** are not copied to Neon; the four
  commands above recreate the sample pages instead.

### Writing to the live API

```bash
curl -i -X POST https://your-project.vercel.app/api/pages/ \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: YOUR-WRITE-KEY' \
  -d '{"title":"Press","body":"News about us","parent":2}'
```
