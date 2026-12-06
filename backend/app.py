"""Chat history demo: per-user conversations with FastAPI and SQLAlchemy.

This is a standalone learning project. It is not KAAL AI code, and the assistant
reply is a placeholder, not an AI model.
"""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from llm import generate_reply
from sqlalchemy import DateTime, ForeignKey, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker
from sqlalchemy.pool import StaticPool

DEV_SECRET = "dev-only-change-me"
SECRET = os.environ.get("JWT_SECRET", DEV_SECRET)
if os.environ.get("APP_ENV") == "production" and SECRET == DEV_SECRET:
    raise RuntimeError("Set JWT_SECRET before running in production")
DB_URL = os.environ.get("DATABASE_URL", "sqlite:///./demo.db")


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.id"
    )


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(10))  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


def normalize_db_url(url: str) -> str:
    """Hosts like Render and Heroku give postgres:// URLs, but SQLAlchemy needs a driver name."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def make_engine(url: str):
    url = normalize_db_url(url)
    if url.startswith("sqlite"):
        # check_same_thread is a SQLite-only option, so it must not be passed to PostgreSQL
        if url.endswith(":memory:"):
            return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


engine = make_engine(DB_URL)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + "$" + digest.hex()


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$")
    candidate = hash_password(password, bytes.fromhex(salt_hex)).split("$")[1]
    return hmac.compare_digest(candidate, digest_hex)


def make_token(user_id: int) -> str:
    payload = {"sub": str(user_id), "exp": now() + timedelta(hours=8)}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Not signed in")
    try:
        data = jwt.decode(authorization[7:], SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired, please sign in again")
    user = db.get(User, int(data["sub"]))
    if not user:
        raise HTTPException(401, "Unknown user")
    return user


def owned_conversation(conv_id: int, user: User, db: Session) -> Conversation:
    """Return the conversation only if it belongs to this user.

    A different user's id gets the same 404 as a missing one, so ids can't be probed.
    """
    conv = db.get(Conversation, conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return conv


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class NewMessage(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


app = FastAPI(title="Chat history demo")
@app.get("/")
def root():
    return {
        "status": "online",
        "message": "Chat History API is running"
    }
ALLOWED_ORIGINS = [
    o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/auth/register", status_code=201)
def register(body: Credentials, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return {"token": make_token(user.id)}


@app.post("/auth/login")
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"token": make_token(user.id)}


@app.get("/conversations")
def list_conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())
    ).all()
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()} for c in rows]


@app.post("/conversations", status_code=201)
def create_conversation(body: NewMessage, user: User = Depends(current_user), db: Session = Depends(get_db)):
    conv = Conversation(user_id=user.id, title=body.content[:60])
    db.add(conv)
    db.flush()
    add_exchange(conv, body.content)
    db.commit()
    return {"id": conv.id, "title": conv.title}


@app.get("/conversations/{conv_id}/messages")
def get_messages(conv_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    conv = owned_conversation(conv_id, user, db)
    return [{"id": m.id, "role": m.role, "content": m.content} for m in conv.messages]


@app.post("/conversations/{conv_id}/messages", status_code=201)
def send_message(conv_id: int, body: NewMessage, user: User = Depends(current_user), db: Session = Depends(get_db)):
    conv = owned_conversation(conv_id, user, db)
    reply = add_exchange(conv, body.content)
    db.commit()
    return {"role": "assistant", "content": reply}


@app.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    conv = owned_conversation(conv_id, user, db)
    db.delete(conv)
    db.commit()


def add_exchange(conv: Conversation, text: str) -> str:
    """Get a reply first, then store both messages. If the reply fails, nothing is saved."""
    history = [{"role": m.role, "content": m.content} for m in conv.messages][-20:]
    reply = generate_reply(history + [{"role": "user", "content": text}])
    conv.messages.append(Message(role="user", content=text))
    conv.messages.append(Message(role="assistant", content=reply))
    conv.updated_at = now()
    return reply
