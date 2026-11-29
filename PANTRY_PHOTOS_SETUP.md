# Cooking Nexus — Pantry photos, phase 1 (backend)

Based on cooking-nexus-all (7).zip. Copy the included backend/ directory into the
existing project root, merging directories and replacing only the eight listed
files. No frontend, credentials, databases, virtual environments or Git metadata
are included.

## Install and test locally (PowerShell)

From the backend directory:
```
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m pip install "Pillow==12.3.0"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe cooking_nexus_audit_tests.py
```

The installed environment was tested with compatible dependencies (not the
exact pinned Windows/Vercel environment). The full suite passed 52/52 and the
standalone audit passed 60/60 in isolated SQLite databases.

## Add table to existing local database
First confirm the configured target is local SQLite; never print the database URL:
```
.\.venv\Scripts\python.exe -c "from app.database import engine; print(engine.dialect.name, engine.url.database)"
```
If it is the expected local database, run:
```
.\.venv\Scripts\python.exe -m app.migrate_pantry_photos
```
The migration only creates the new pantry_photos table if absent. Existing
pantry records remain untouched. The normal application startup also creates
missing tables. No truncation or reset is needed. For production, schedule the
same migration against the verified production database before enabling the
feature or let the existing startup create missing tables. PostgreSQL execution
and concurrent quota enforcement have not been tested here.

## API (authenticated)
- GET /pantry/image-library: 107 catalog entries with key, name, category.
- POST /pantry/{id}/photo/library: JSON {"image_key":"tomato"}.
- POST /pantry/{id}/photo: raw JPEG, PNG, WebP bytes with matching Content-Type.
  Not multipart/form-data. Browser clients should send the File directly.
- GET /pantry/{id}/photo: private JPEG, no-store.
- DELETE /pantry/{id}/photo: removes selected/custom image, retains pantry item.
- Pantry responses now include image_key (nullable) and has_custom_photo.

The catalog metadata is ready; artwork and frontend picker are phase 2.
All photo mutations are owner-scoped. Custom photos are re-encoded to JPEG,
max 512 pixels per side and 256 KiB, with metadata removed. Upload max 2 MiB,
12 megapixels, no animation. Max 50 custom photos per user, about 12.5 MiB
maximum stored image bytes per user. PostgreSQL uses a per-user row lock to
serialize photo mutations; SQLite concurrency was not tested. Production
rate limiting and total storage monitoring remain necessary.

Only backend source and tests are included. No deployment, Git push, or
production data modification was performed.
