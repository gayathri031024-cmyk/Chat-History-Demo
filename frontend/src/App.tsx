import { useCallback, useEffect, useState } from "react";
import { api, ApiError, ChatMessage, ConversationSummary } from "./api";

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

function useLoader<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<Load<T>>({ status: "loading" });
  const run = useCallback(() => {
    setState({ status: "loading" });
    fn()
      .then((data) => setState({ status: "ready", data }))
      .catch((e: unknown) =>
        setState({ status: "error", message: e instanceof Error ? e.message : "Something went wrong." })
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(run, [run]);
  return { state, reload: run };
}

export default function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("token"));
  const save = (t: string | null) => {
    if (t) sessionStorage.setItem("token", t);
    else sessionStorage.removeItem("token");
    setToken(t);
  };
  return token ? <History token={token} onSignOut={() => save(null)} /> : <SignIn onToken={save} />;
}

function SignIn({ onToken }: { onToken: (t: string) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (mode: "login" | "register") => {
    setBusy(true);
    setError("");
    try {
      const { token } = await (mode === "login" ? api.login : api.register)(email, password);
      onToken(token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="card">
      <h1>Chat history demo</h1>
      <p className="muted">Standalone practice project. Not KAAL AI code.</p>
      <label>Email<input value={email} onChange={(e) => setEmail(e.target.value)} type="email" /></label>
      <label>Password (8+ characters)<input value={password} onChange={(e) => setPassword(e.target.value)} type="password" /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="row">
        <button disabled={busy} onClick={() => submit("login")}>Sign in</button>
        <button disabled={busy} className="secondary" onClick={() => submit("register")}>Create account</button>
      </div>
    </main>
  );
}

function History({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const [openId, setOpenId] = useState<number | null>(null);
  const { state, reload } = useLoader(() => api.list(token), [token]);

  // An expired session is not a generic failure: send the user back to sign in.
  useEffect(() => {
    if (state.status === "error" && /expired|signed in/i.test(state.message)) onSignOut();
  }, [state, onSignOut]);

  return (
    <main className="layout">
      <aside>
        <div className="row spread">
          <h2>History</h2>
          <button className="secondary" onClick={onSignOut}>Sign out</button>
        </div>
        <button onClick={() => setOpenId(null)}>New conversation</button>
        {state.status === "loading" && <p className="muted" aria-busy="true">Loading your conversations…</p>}
        {state.status === "error" && (
          <div role="alert" className="error-box">
            <p>{state.message}</p>
            <button onClick={reload}>Try again</button>
          </div>
        )}
        {state.status === "ready" && state.data.length === 0 && (
          <p className="muted">No conversations yet. Start one and it will appear here.</p>
        )}
        {state.status === "ready" && (
          <ul>
            {state.data.map((c: ConversationSummary) => (
              <li key={c.id}>
                <button className={c.id === openId ? "item active" : "item"} onClick={() => setOpenId(c.id)}>
                  {c.title}
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
      <Chat
        key={openId ?? "new"}
        token={token}
        conversationId={openId}
        onCreated={(id) => { setOpenId(id); reload(); }}
        onDeleted={() => { setOpenId(null); reload(); }}
        onUpdated={reload}
      />
    </main>
  );
}

function Chat(props: {
  token: string;
  conversationId: number | null;
  onCreated: (id: number) => void;
  onDeleted: () => void;
  onUpdated: () => void;
}) {
  const { token, conversationId } = props;
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState("");
  const [extra, setExtra] = useState<ChatMessage[]>([]);
  const { state, reload } = useLoader<ChatMessage[]>(
    () => (conversationId === null ? Promise.resolve([]) : api.messages(token, conversationId)),
    [token, conversationId]
  );

  const send = async () => {
    const text = draft.trim();
    if (!text) return;
    setSending(true);
    setSendError("");
    try {
      if (conversationId === null) {
        const created = await api.create(token, text);
        props.onCreated(created.id);
      } else {
        const reply = await api.send(token, conversationId, text);
        setExtra((m) => [...m, { role: "user", content: text }, reply]);
        props.onUpdated();
      }
      setDraft("");
    } catch (e) {
      // keep the draft so the user doesn't lose what they typed
      setSendError(e instanceof ApiError ? e.message : "Message not sent.");
    } finally {
      setSending(false);
    }
  };

  const remove = async () => {
    if (conversationId === null || !window.confirm("Delete this conversation?")) return;
    try {
      await api.remove(token, conversationId);
      props.onDeleted();
    } catch (e) {
      setSendError(e instanceof Error ? e.message : "Could not delete.");
    }
  };

  const messages = state.status === "ready" ? [...state.data, ...extra] : [];

  return (
    <section className="chat">
      {conversationId !== null && (
        <div className="row spread">
          <span className="muted">Conversation #{conversationId}</span>
          <button className="secondary" onClick={remove}>Delete</button>
        </div>
      )}
      {state.status === "loading" && <p className="muted" aria-busy="true">Loading messages…</p>}
      {state.status === "error" && (
        <div role="alert" className="error-box">
          <p>{state.message}</p>
          <button onClick={reload}>Try again</button>
        </div>
      )}
      {state.status === "ready" && messages.length === 0 && <p className="muted">Ask anything to begin.</p>}
      <div className="messages">
        {messages.map((m, i) => (
          <p key={i} className={m.role === "user" ? "bubble user" : "bubble"}>{m.content}</p>
        ))}
      </div>
      {sendError && <p role="alert" className="error">{sendError}</p>}
      <div className="row">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder="Type a message"
          maxLength={4000}
        />
        <button disabled={sending || !draft.trim()} onClick={send}>{sending ? "Sending…" : "Send"}</button>
      </div>
    </section>
  );
}
