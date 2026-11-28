# Cooking Nexus — Backend (FastAPI + MySQL)

The REST API for the [Cooking Nexus frontend](https://github.com/iou3421/cooking-nexus). It implements every route in the frontend's `BACKEND_INTEGRATION.md`, with the JSON shapes that `src/api/http.js` expects.

## Quick start

Requirements: Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# put a JWT_SECRET in .env (and DATABASE_URL if you're using MySQL)

python -m app.seed                 # sample recipes + demo account
uvicorn app.main:app --reload      # http://127.0.0.1:8000
```

- API docs (try every route in the browser): http://127.0.0.1:8000/docs
- Demo login: `demo@cookingnexus.local` / `demo-password`

### Using MySQL

If `DATABASE_URL` is not set, the app uses a local SQLite file so you can test without installing anything. To use MySQL:

```sql
CREATE DATABASE cooking_nexus CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'cooking'@'localhost' IDENTIFIED BY 'your-password';
GRANT ALL PRIVILEGES ON cooking_nexus.* TO 'cooking'@'localhost';
```

Then set this in `.env`:

```
DATABASE_URL=mysql+pymysql://cooking:your-password@127.0.0.1:3306/cooking_nexus
```

The tables are created automatically on startup. `schema.sql` has the same tables as plain SQL, for reference or to run by hand.

### Connecting the frontend

In the frontend repo's `.env`:

```
VITE_DATA_MODE=http
VITE_API_BASE_URL=/api
```

Run `npm run dev` there, with this API running on port 8000. Vite forwards `/api/*` to the API.

## Tests

```bash
pytest
```

The 18 tests use a separate throwaway database. They cover registration and login, logout invalidating old cookies, blocking other origins, pantry CRUD with null expiration dates, two-user privacy (User B can't see or edit User A's items or drafts), discover filters, unique favorites and likes, comments, and cascade deletes.

## Project layout

```text
app/
  main.py          # creates the app, CSRF origin check, registers routers
  config.py        # settings from .env
  database.py      # SQLAlchemy engine/session
  models.py        # database tables
  schemas.py       # request validation (Pydantic)
  security.py      # Argon2 passwords, JWT cookie, get_current_user
  recipe_views.py  # recipe -> JSON helpers, visibility/ownership checks
  routers/
    auth.py        # /auth/register, /auth/login, /auth/logout, /me
    pantry.py      # /pantry
    recipes.py     # /recipes/discover, /recipes/{id}, /favorites
    shopping.py    # /shopping-list
    community.py   # /community/recipes..., /comments/{id}
  seed.py          # python -m app.seed
  seed_data.json   # sample data copied from the frontend demo
tests/test_api.py
schema.sql
```

## Routes

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/auth/register` | `{email, password (8+), display_name}` → 201; 409 if email is taken |
| POST | `/auth/login` | Sets an HttpOnly `cn_session` cookie (60 min) |
| POST | `/auth/logout` | Clears the cookie and invalidates old tokens → 204 |
| GET / PATCH | `/me` | PATCH accepts `{display_name, dietary_preferences}` |
| GET / POST | `/pantry` | Owner's items only |
| PATCH / DELETE | `/pantry/{id}` | 404 if not yours |
| POST | `/recipes/discover` | `{search, dietary_tags, quick, budget}`; adds `missing_ingredients` and `have_count` |
| GET | `/recipes/{id}` | Cookbook recipe, published community recipe, or your own draft |
| GET | `/favorites` | Full recipe objects |
| POST / DELETE | `/favorites/{recipeId}` | One per user per recipe |
| GET / POST | `/shopping-list` | |
| PATCH / DELETE | `/shopping-list/{id}` | |
| GET | `/community/recipes` | Published only |
| GET | `/community/recipes/mine` | Your drafts and published recipes |
| POST | `/community/recipes` | Creates a private draft |
| PATCH / DELETE | `/community/recipes/{id}` | Author only |
| POST | `/community/recipes/{id}/publish` | `{is_published: true/false}` |
| POST / DELETE | `/community/recipes/{id}/like` | One like per user |
| POST | `/community/recipes/{id}/comments` | `{body}` (1–1000 chars) |
| DELETE | `/comments/{id}` | Comment author only |

## Security

- Passwords are hashed with Argon2. Password hashes are never returned.
- The JWT lives in an HttpOnly, SameSite=Lax cookie. Set `COOKIE_SECURE=true` under HTTPS.
- Every query is filtered by the logged-in user's id. A client-sent `user_id` is ignored.
- Someone else's private item or draft returns 404, not 403, so its existence isn't revealed.
- For CSRF, POST/PATCH/DELETE requests from origins not in `ALLOWED_ORIGINS` are rejected.

## Not built yet

- **Cookbook ingestion and the local LLM.** `/recipes/discover` filters the stored recipes (the 6 labeled samples from the frontend). Real cookbook recipes can be added as rows with `source_type="cookbook"` and a real `source_label`.
- Login rate limiting, database migrations (Alembic), image uploads, and retailer ordering are out of scope for now.
