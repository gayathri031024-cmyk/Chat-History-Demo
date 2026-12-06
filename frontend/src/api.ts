const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type ConversationSummary = { id: number; title: string; updated_at: string };
export type ChatMessage = { id?: number; role: "user" | "assistant"; content: string };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, token: string | null, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
  } catch {
    // fetch itself failed: server down, no network, or blocked by CORS
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail = "Something went wrong.";
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* response had no JSON body */
    }
    throw new ApiError(res.status, typeof detail === "string" ? detail : "Invalid input.");
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  login: (email: string, password: string) =>
    request<{ token: string }>("/auth/login", null, { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string) =>
    request<{ token: string }>("/auth/register", null, { method: "POST", body: JSON.stringify({ email, password }) }),
  list: (token: string) => request<ConversationSummary[]>("/conversations", token),
  create: (token: string, content: string) =>
    request<{ id: number; title: string }>("/conversations", token, { method: "POST", body: JSON.stringify({ content }) }),
  messages: (token: string, id: number) => request<ChatMessage[]>(`/conversations/${id}/messages`, token),
  send: (token: string, id: number, content: string) =>
    request<ChatMessage>(`/conversations/${id}/messages`, token, { method: "POST", body: JSON.stringify({ content }) }),
  remove: (token: string, id: number) => request<void>(`/conversations/${id}`, token, { method: "DELETE" }),
};
