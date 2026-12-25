import os
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
ADMIN_USERNAME = (os.getenv("ADMIN_USERNAME") or "hacker_boyz_99").strip().lower()

router = APIRouter(tags=["jarvesh-posts"])
app = FastAPI(title="JARVESH Chat Module")


def _default_get_conn():
    if not DATABASE_URL or psycopg is None:
        raise RuntimeError("DATABASE_URL ya psycopg configured nahi hai")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def _default_get_current_user(request: Request):
    auth = (request.headers.get("Authorization") or "").strip()
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    if not token:
        token = (request.cookies.get("jarvesh_token") or request.cookies.get("token") or "").strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login zaroori hai")

    with _default_get_conn() as conn:
        for query in (
            """
            SELECT u.id, u.username, COALESCE(u.verified, FALSE) AS verified
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = %s
            LIMIT 1
            """,
            """
            SELECT id, username, COALESCE(verified, FALSE) AS verified
            FROM users
            WHERE username = %s
            LIMIT 1
            """,
        ):
            try:
                row = conn.execute(query, (token,)).fetchone()
                if row:
                    return dict(row)
            except Exception:
                continue

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")


def _resolve_get_conn():
    g = globals()
    fn = g.get("get_conn")
    return fn if callable(fn) else _default_get_conn


def _resolve_get_current_user():
    g = globals()
    fn = g.get("get_current_user")
    return fn if callable(fn) else _default_get_current_user


def _row_dict(row, cols):
    if row is None:
        return None
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, "_mapping"):
        return dict(row._mapping)
    return {cols[i]: row[i] for i in range(len(cols))}


def _user_id(user):
    if isinstance(user, dict):
        return user.get("id")
    return getattr(user, "id", None)


def _user_name(user) -> str:
    val = user.get("username") if isinstance(user, dict) else getattr(user, "username", "")
    return (val or "").strip()


def _user_verified(user) -> bool:
    val = user.get("verified", False) if isinstance(user, dict) else getattr(user, "verified", False)
    return bool(val)


def _is_admin(user) -> bool:
    return bool(ADMIN_USERNAME and _user_name(user).lower() == ADMIN_USERNAME)


def init_posts_table():
    get_conn_fn = _resolve_get_conn()
    with get_conn_fn() as conn:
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


@router.on_event("startup")
def _on_startup():
    try:
        init_posts_table()
    except Exception as exc:
        print(f"Posts table init warning: {exc}")


class PostCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


@router.get("/api/posts")
def get_all_posts(request: Request):
    user = _resolve_get_current_user()(request)
    uid = _user_id(user)
    admin = _is_admin(user)
    cols = ["id", "user_id", "content", "created_at", "username", "verified"]

    with _resolve_get_conn()() as conn:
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
        item = _row_dict(r, cols)
        item["verified"] = bool(item.get("verified", False))
        item["can_delete"] = bool(admin or item.get("user_id") == uid)
        posts.append(item)

    return {
        "posts": posts,
        "current_user": _user_name(user),
        "current_user_id": uid,
        "is_admin": admin,
    }


@router.post("/api/posts", status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, request: Request):
    user = _resolve_get_current_user()(request)
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Post empty hai")

    uid = _user_id(user)
    uname = _user_name(user)
    verified = _user_verified(user)
    cols = ["id", "user_id", "content", "created_at"]

    with _resolve_get_conn()() as conn:
        row = conn.execute(
            """
            INSERT INTO posts (user_id, content)
            VALUES (%s, %s)
            RETURNING id, user_id, content, TO_CHAR(created_at, 'DD Mon HH24:MI') AS created_at
            """,
            (uid, content),
        ).fetchone()
        conn.commit()

    post = _row_dict(row, cols)
    post["username"] = uname
    post["verified"] = verified
    post["can_delete"] = True
    return {"post": post}


@router.delete("/api/posts/{post_id}")
def delete_post(post_id: int, request: Request):
    user = _resolve_get_current_user()(request)
    uid = _user_id(user)
    admin = _is_admin(user)

    with _resolve_get_conn()() as conn:
        row = conn.execute("SELECT id, user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Post nahi mila")

        data = _row_dict(row, ["id", "user_id"])
        if not (admin or data.get("user_id") == uid):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Aap sirf apni post delete kar sakte ho",
            )

        conn.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()

    return {"deleted": True, "id": post_id}


@router.get("/social", response_class=HTMLResponse)
def social_page():
    path = os.path.join("static", "social.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return JSONResponse({"detail": "static/social.html nahi mila"}, status_code=404)


app.include_router(router)
