// Every call from the website goes to the backend through this file (Next.js forwards /api/* to it).
import type {
  ChatMessage, ChatReply, Facets, Judgement, Recipe, RecipeCardData, SearchFilters, SearchMode, SearchResult, User,
} from "@/lib/types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function errorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: keep the readable part ("Value error, Add at least one ingredient.")
    return detail.map((d) => String(d?.msg ?? d).replace(/^Value error, /, "")).join(" ");
  }
  return fallback;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
  });
  // Session expired on a protected page: clear the cookie and go to the login page.
  if (response.status === 401 && !path.startsWith("/auth/") && typeof window !== "undefined") {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, errorMessage(body.detail, `Request failed (${response.status})`));
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  signup: (name: string, email: string, password: string) => post<User>("/auth/register", { name, email, password }),
  login: (email: string, password: string) => post<User>("/auth/login", { email, password }),
  logout: () => post<void>("/auth/logout"),
  me: () => request<User>("/auth/me"),

  topRecipes: (limit = 10) => request<RecipeCardData[]>(`/recipes/top?limit=${limit}`),
  recipe: (id: string) => request<Recipe>(`/recipes/${encodeURIComponent(id)}`),
  facets: () => request<Facets>("/recipes/facets"),

  search: (mode: SearchMode, value: string | string[], filters: SearchFilters = {}) =>
    post<SearchResult>("/search", {
      ...(mode === "name" ? { mode, query: value } : { mode, ingredients: value }),
      filters,
    }),
  judgement: (queryId: string) => request<Judgement>(`/judgements/${queryId}`),
  chat: (messages: ChatMessage[]) => post<ChatReply>("/chat", { messages }),
};
