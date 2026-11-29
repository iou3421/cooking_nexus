"""App settings, read from environment variables (or a .env file)."""
import os
import secrets

from dotenv import load_dotenv

load_dotenv()

# MySQL example: mysql+pymysql://cooking:password@127.0.0.1:3306/cooking_nexus
# Falls back to a local SQLite file so the app runs without MySQL installed.
DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///./cooking_nexus.db"

if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1,
    )

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+psycopg://",
        1,
    )

JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    # Fine for local testing; everyone gets logged out when the server restarts.
    JWT_SECRET = secrets.token_urlsafe(32)
    print("WARNING: JWT_SECRET is not set. Using a temporary random secret.")

JWT_ALGORITHM = "HS256"
SESSION_MINUTES = int(os.getenv("SESSION_MINUTES", "60"))
COOKIE_NAME = "cn_session"
# Set COOKIE_SECURE=true when the site runs over HTTPS.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

# Browser origins allowed to make state-changing requests (CSRF protection).
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

# ---- Local recipe model (Ollama). Optional: the app works fully with it off. ----
# Turn on with LLM_ENABLED=true in .env. The model only writes one-line reasons
# for recipes the backend already ranked. It must run on this same computer.
LLM_ENABLED = os.getenv("LLM_ENABLED", "false").lower() == "true"
LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "gemma3:4b")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "10"))
LLM_TOP_N = int(os.getenv("LLM_TOP_N", "4"))          # how many top recipes get a reason
LLM_KEEP_ALIVE = os.getenv("LLM_KEEP_ALIVE", "30m")   # keep the model loaded between requests

# Login rate limiting
LOGIN_RATE_WINDOW_SECONDS = 15 * 60
LOGIN_RATE_EMAIL_LIMIT = 5
LOGIN_RATE_IP_LIMIT = 30