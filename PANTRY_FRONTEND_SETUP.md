# Pantry photos — phase 2: connected UI

Requires the phase 1 backend patch already installed. Based on frontend source
from cooking-nexus-all (7).zip. Merge the included cooking-nexus-main folder
into the project root; no backend, credentials or databases are included.

## Run locally in two PowerShell windows

Backend:
```
cd "E:\sophmore project\cooking-nexus-all\backend"
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m app.migrate_pantry_photos
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Confirm the database target is local SQLite before running the migration.

Frontend:
```
cd "E:\sophmore project\cooking-nexus-all\cooking-nexus-main"
$env:VITE_DATA_MODE = "http"
$env:VITE_API_BASE_URL = "/api"
npm run dev
```
Visit the local URL Vite prints. Existing local account or SQLite demo credentials
can be used (production demo passwords are random).

## Verification
```
npm run check
node scripts/check-pantry-photos.mjs
npm run build
```
The first two commands passed in the preparation environment. Modified JS/JSX
syntax parsed without errors. Full Vite build and real browser testing are not
verified here. The new test uses mocked fetch to check the HTTP request contract;
it is not an end-to-end integration test.

## Manual acceptance
- Add a pantry item without an image; existing records remain usable.
- Pick a catalog entry (search and filter by category); name is editable.
- Upload a real JPEG, PNG or WebP <=2 MiB and confirm the preview and saved card.
- Reload; the photo persists. Replace it with a library image, then remove the photo.
- In another account, create the same ingredient with a different photo.
- Confirm no other account's pantry items appear. Resize to mobile width.
- Try an invalid file; the backend must reject it. If item details were already
  saved, retry the photo on the same item rather than adding a duplicate.

The library uses 107 catalog entries with temporary illustrated emoji tiles.
Actual shared ingredient photo assets have NOT been added; the pantryArtwork
manifest is ready for local image paths in a subsequent artwork phase. Private
custom photos are real and retrieved through the authenticated API using blob
URLs, not stored in browser localStorage. The mock demo supports library
selection and removal but intentionally does not support custom uploads.

No production changes were made. Do not push until the local browser and Vite
build checks pass, and then verify the additive migration and deployment.
