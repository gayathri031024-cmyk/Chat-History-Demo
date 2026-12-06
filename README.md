# Chat history demo

A small standalone project that shows per-user chat history with clear loading, empty and error states. Replies come from a Groq-hosted model when a `GROQ_API_KEY` is set. It is a practice project and not KAAL AI code.

## Live demo

https://chat-history-demo.vercel.app

The first load can take up to a minute because the free hosting sleeps when idle. This is a demo, so please don't enter real passwords or personal information.

## What it does

- Register and sign in (JWT, passwords hashed with PBKDF2).
- Create conversations, send messages, reopen old chats, delete chats.
- Every conversation belongs to one user. Another user's conversation id returns 404.
- The History list shows loading, empty, error (with Try again) and expired-session states.
- A failed model call shows an error and saves nothing, so History never holds half-finished exchanges.

## AI replies (Groq)

1. Create a free API key at console.groq.com.
2. Set it in the terminal where you start the backend (PowerShell):

   ```
   $env:GROQ_API_KEY="your-key"
   uvicorn app:app --reload
   ```

3. Ask a question in the chat. The default model is `openai/gpt-oss-20b`, and you can change it with the `GROQ_MODEL` environment variable.

Never commit your key. Without a key the app still runs and returns a simple placeholder reply, which is useful for testing.

## Run it locally

Backend (Python 3.11+), from the `backend` folder:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app:app --reload
```

On Mac or Linux, activate with `source .venv/bin/activate`.

Tests (inside the same virtual environment):

```
python -m pytest -q
```

Frontend, from the `frontend` folder:

```
npm install
npm run dev
```

Then open http://localhost:5173. Set `JWT_SECRET` for anything beyond local use.

## Deploy

Backend (for example Render, Python web service, root directory `backend`):

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Environment variables: `APP_ENV=production`, `PYTHON_VERSION=3.11.9`, `JWT_SECRET` (long random value), `DATABASE_URL` (PostgreSQL, for example from Neon), `ALLOWED_ORIGINS` (your frontend URL, comma separated for several)

Frontend (for example Vercel, root directory `frontend`):

- Build command: `npm run build`, output directory: `dist`
- Environment variable: `VITE_API_URL` set to the backend URL, with no trailing slash

Never commit `.env` files or keys.

## Layout

```
backend/app.py        models, auth, endpoints
backend/llm.py        model call with a placeholder fallback
backend/test_app.py   tests, including cross-user access and database URL handling
frontend/src/api.ts   fetch wrapper with clear error messages
frontend/src/App.tsx  sign-in, History list, chat view
```

## Limitations

- Each reply is a single model call using the recent conversation. There is no retrieval and no long-term memory.
- AI replies can be inaccurate.
- No rate limiting, so it is not meant for real users or public traffic.

## Ideas to extend

- Render Markdown in replies
- Rename conversations; search history
- Pagination for long lists
- Component tests with Vitest
