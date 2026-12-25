import os
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
ADMIN_USERNAME = (os.getenv("ADMIN_USERNAME") or "hacker_boyz_99").strip()

app = FastAPI(title="JARVESH Social")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL set nahi hai")
    if psycopg is None:
        raise RuntimeError("psycopg install nahi hai")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def _extract_bearer_token(request: Request) -> str:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.cookies.get("jarvesh_token") or "").strip()


def get_current_user(request: Request):
    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login zaroori hai")

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, COALESCE(u.verified, FALSE) AS verified
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = %s
            LIMIT 1
            """,
            (token,),
        ).fetchone()

        if not row:
            # Fallback agar token directly username/id ho ya sessions table alag ho
            row = conn.execute(
                """
                SELECT id, username, COALESCE(verified, FALSE) AS verified
                FROM users
                WHERE username = %s
                LIMIT 1
                """,
                (token,),
            ).fetchone()

    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    return dict(row)


def is_admin_user(user: dict) -> bool:
    username = (user.get("username") or "").strip()
    return bool(ADMIN_USERNAME and username == ADMIN_USERNAME)


def init_db():
    if not DATABASE_URL or psycopg is None:
        return
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_id_desc ON posts(id DESC);")
        conn.commit()


@app.on_event("startup")
def on_startup():
    try:
        init_db()
    except Exception as exc:
        print(f"DB init warning: {exc}")


class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


router = APIRouter(prefix="/api", tags=["jarvesh"])


@router.get("/me")
def api_me(user=Depends(get_current_user)):
    return {
        "id": user["id"],
        "username": user["username"],
        "verified": bool(user.get("verified", False)),
        "is_admin": is_admin_user(user),
    }


@router.get("/posts")
def get_all_posts(user=Depends(get_current_user)):
    current_id = user["id"]
    admin = is_admin_user(user)

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                p.id,
                p.user_id,
                p.content,
                TO_CHAR(p.created_at, 'DD Mon HH24:MI') AS created_at,
                u.username,
                COALESCE(u.verified, FALSE) AS verified
            FROM posts p
            JOIN users u ON u.id = p.user_id
            ORDER BY p.id DESC
            LIMIT 100
            """
        ).fetchall()

    posts = []
    for r in rows:
        item = dict(r)
        item["verified"] = bool(item.get("verified", False))
        item["is_owner"] = item.get("user_id") == current_id
        item["can_delete"] = bool(admin or item["is_owner"])
        posts.append(item)

    return {"posts": posts, "current_user_id": current_id, "is_admin": admin}


@router.post("/posts", status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, user=Depends(get_current_user)):
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Post empty hai")

    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO posts (user_id, content)
            VALUES (%s, %s)
            RETURNING id, user_id, content, TO_CHAR(created_at, 'DD Mon HH24:MI') AS created_at
            """,
            (user["id"], content),
        ).fetchone()
        conn.commit()

    post = dict(row)
    post["username"] = user["username"]
    post["verified"] = bool(user.get("verified", False))
    post["is_owner"] = True
    post["can_delete"] = True
    return {"post": post}


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, user=Depends(get_current_user)):
    current_id = user["id"]
    admin = is_admin_user(user)

    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, user_id FROM posts WHERE id = %s",
            (post_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Post nahi mila")

        owner_id = row["user_id"]
        if not (admin or owner_id == current_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Aap sirf apni post delete kar sakte ho",
            )

        conn.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()

    return {"deleted": True, "id": post_id}


app.include_router(router)


@app.get("/social", response_class=HTMLResponse)
def social_page():
    path = os.path.join("static", "social.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return JSONResponse({"detail": "static/social.html nahi mila"}, status_code=404)
