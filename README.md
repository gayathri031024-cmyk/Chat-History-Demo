# Chat history demo

A small standalone project that shows one idea: per-user chat history with clear
loading, empty and error states. It is a practice project and **not KAAL AI code**.
Without a `GROQ_API_KEY` the assistant reply is a placeholder. With a key set, replies come from a Groq-hosted model.

## What it does
- Register and sign in (JWT, passwords hashed with PBKDF2).
- Create conversations, send messages, reopen old chats, delete chats.
- Every conversation belongs to one user. Another user's conversation id returns 404.
- The History list shows loading, empty, error (with Try again) and expired-session states.

## Real AI replies (optional)
Create a free key at console.groq.com and set it before starting the backend.
PowerShell:  `$env:GROQ_API_KEY="your-key"`  then  `uvicorn app:app --reload`
Never commit the key. If the model call fails, the user sees an error and nothing is saved.
Set `GROQ_MODEL` if the default model name is retired.

## Run it
Backend (Python 3.11+):

    cd backend
    pip install -r requirements.txt
    uvicorn app:app --reload

Tests:

    cd backend && python -m pytest -q

Frontend:

    cd frontend
    npm install
    npm run dev        # http://localhost:5173

Set JWT_SECRET for anything beyond local use.

## Deploy (optional)
Backend (for example Render, Python web service, root directory `backend`):
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Environment variables: `APP_ENV=production`, `JWT_SECRET` (long random value),
  `DATABASE_URL` (PostgreSQL, for example from Neon, Supabase or Render),
  `ALLOWED_ORIGINS` (your frontend URL, comma separated for several)

Frontend (for example Vercel, root directory `frontend`):
- Build command: `npm run build`, output directory: `dist`
- Environment variable: `VITE_API_URL` set to the backend URL

Notes: free tiers sleep when idle, so the first request can take up to a minute.
This is a demo, so don't enter real passwords. Never commit `.env` files.

## Layout
    backend/app.py        models, auth, endpoints
    backend/test_app.py   13 tests, including cross-user access and database URL handling
    frontend/src/api.ts   fetch wrapper with clear error messages
    frontend/src/App.tsx  sign-in, History list, chat view

## Ideas to extend
- Rename conversations; search history
- Pagination for long lists
- Component tests with Vitest
