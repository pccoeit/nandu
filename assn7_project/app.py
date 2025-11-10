from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import json
import os
import hashlib
import bcrypt

app = FastAPI()

DATA_FILE = "users.json"
BASE_DIR = os.path.dirname(__file__)
DATA_PATH = os.path.join(BASE_DIR, DATA_FILE)

templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")


# --------------------------
# load/save JSON data
# --------------------------
def load_users():
    if not os.path.exists(DATA_PATH):
        return {}
    with open(DATA_PATH, "r") as f:
        return json.load(f)


def save_users(users):
    with open(DATA_PATH, "w") as f:
        json.dump(users, f, indent=4)


# --------------------------
# Helpers: hashlib + bcrypt
# --------------------------
def _sha256_digest(password: str, salt: bytes) -> bytes:
    """Return raw sha256 digest of password+salt."""
    m = hashlib.sha256()
    m.update(password.encode("utf-8"))
    m.update(salt)
    return m.digest()


def hash_password(password: str):
    """Generate salt and bcrypt-hash of sha256(password+salt).

    Returns (salt_hex, bcrypt_hash_str)
    """
    salt = os.urandom(16)
    digest = _sha256_digest(password, salt)
    bhash = bcrypt.hashpw(digest, bcrypt.gensalt())
    return salt.hex(), bhash.decode("utf-8")


def verify_password(password: str, salt_hex: str, stored_bhash: str) -> bool:
    salt = bytes.fromhex(salt_hex)
    digest = _sha256_digest(password, salt)
    try:
        return bcrypt.checkpw(digest, stored_bhash.encode("utf-8"))
    except ValueError:
        return False


# --------------------------
# Routes
# --------------------------


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    # Provide a small Jinja-friendly `url_for` wrapper that maps Flask's
    # `filename` kwarg to Starlette's `path` for static files so existing
    # templates using `url_for('static', filename='...')` keep working.
    def jinja_url_for(name: str, **kwargs):
        if "filename" in kwargs and "path" not in kwargs:
            kwargs["path"] = kwargs.pop("filename")
        return request.url_for(name, **kwargs)

    return templates.TemplateResponse("index.html", {"request": request, "url_for": jinja_url_for})


@app.post("/register")
async def register(username: str = Form(...), password: str = Form(...)):
    users = load_users()

    if username in users:
        return HTMLResponse("Username already exists!", status_code=400)

    salt_hex, bhash = hash_password(password)
    users[username] = {"salt": salt_hex, "bcrypt": bhash}
    save_users(users)

    return HTMLResponse("Registration successful! You can now log in.")


@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    users = load_users()

    if username not in users:
        return HTMLResponse("No such user found!", status_code=404)

    user_record = users[username]
    salt_hex = user_record.get("salt")
    stored_bhash = user_record.get("bcrypt")

    if not salt_hex or not stored_bhash:
        return HTMLResponse("User record malformed.", status_code=500)

    if verify_password(password, salt_hex, stored_bhash):
        def jinja_url_for(name: str, **kwargs):
            if "filename" in kwargs and "path" not in kwargs:
                kwargs["path"] = kwargs.pop("filename")
            return request.url_for(name, **kwargs)

        return templates.TemplateResponse("success.html", {"request": request, "user": username, "url_for": jinja_url_for})
    else:
        return HTMLResponse("Incorrect password!", status_code=401)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
