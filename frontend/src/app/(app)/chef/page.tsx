"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { ChefReply } from "@/components/ChefReply";
import { ErrorMessage } from "@/components/ErrorMessage";
import { api } from "@/lib/api";
import type { ChatMessage, ChatReply } from "@/lib/types";

type Turn = { role: "user"; content: string } | { role: "assistant"; reply: ChatReply };

const SUGGESTIONS = [
  "I have eggs, potatoes and harissa. What can I cook tonight?",
  "My guest doesn't eat meat. Something quick and not too spicy?",
  "What is makroudh, and how long does it take to make?",
];

/** Conversation with the chef assistant (a LangGraph agent calling the recipe MCP server). */
export default function ChefPage() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Block body: recent browsers return a Promise from scrollIntoView, which React must not get as a cleanup.
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, loading]);

  async function send(text: string) {
    const question = text.trim();
    if (!question || loading) return;
    const next: Turn[] = [...turns, { role: "user", content: question }];
    setTurns(next);
    setDraft("");
    setError(null);
    setLoading(true);
    const history: ChatMessage[] = next.map((t) =>
      t.role === "user" ? t : { role: "assistant", content: t.reply.reply });
    try {
      const reply = await api.chat(history.slice(-20));
      setTurns([...next, { role: "assistant", reply }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The chef could not answer. Try again.");
    } finally {
      setLoading(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(draft);
  }

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-4xl font-extrabold tracking-tight">Ask the chef</h1>
      <p className="mt-1 text-ink/70">
        Tell it what you have, who you cook for, how much time you’ve got. It searches the cookbooks and
        answers with recipes you can open.
      </p>

      {turns.length === 0 && (
        <ul className="mt-8 space-y-2" aria-label="Example questions">
          {SUGGESTIONS.map((s) => (
            <li key={s}>
              <button onClick={() => send(s)}
                      className="w-full rounded-lg border-2 border-ink/10 bg-white px-4 py-3 text-left hover:border-door">
                {s}
              </button>
            </li>
          ))}
        </ul>
      )}

      <ol className="mt-8 space-y-6" aria-label="Conversation">
        {turns.map((turn, i) => (
          <li key={i} className={turn.role === "user" ? "flex justify-end" : ""}>
            {turn.role === "user" ? (
              <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-door px-4 py-2.5 text-white">{turn.content}</p>
            ) : (
              <article aria-label="Chef's answer" className="rounded-2xl rounded-bl-sm border-2 border-ink/10 bg-white p-5">
                <ChefReply reply={turn.reply} />
              </article>
            )}
          </li>
        ))}
        {loading && <li className="text-ink/60">The chef is looking through the cookbooks…</li>}
      </ol>
      <div ref={end} />

      <div className="mt-6"><ErrorMessage message={error} /></div>

      <form onSubmit={submit} className="sticky bottom-4 mt-6 flex gap-2 rounded-2xl bg-door p-2 shadow-lg">
        <input value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Your question" maxLength={2000}
               placeholder="Ask about a dish, your ingredients, a guest…"
               className="min-h-12 flex-1 rounded-xl bg-white px-4 text-ink placeholder:text-ink/45 focus:outline-none" />
        <button disabled={!draft.trim() || loading}
                className="min-h-12 rounded-xl bg-white px-5 font-bold text-door hover:bg-sky disabled:opacity-60">
          Ask
        </button>
      </form>
    </div>
  );
}
