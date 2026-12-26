"""Create a local .env with a random signing secret; never replaces an existing file."""

import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
try:
    with path.open("x", encoding="utf-8") as file:
        file.write(f"SECRET_KEY={secrets.token_hex(32)}\nAPP_ENV=development\n")
    print("Created .env. Keep it private and out of version control.")
except FileExistsError:
    print(".env already exists. Left unchanged.")
