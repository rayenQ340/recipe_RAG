"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { ErrorMessage } from "@/components/ErrorMessage";
import { api } from "@/lib/api";

const TEXT = {
  login: { title: "Log in", button: "Log in", other: "No account yet?", otherHref: "/signup", otherLabel: "Sign up" },
  signup: { title: "Create your account", button: "Sign up", other: "Already have an account?", otherHref: "/login", otherLabel: "Log in" },
};

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const text = TEXT[mode];

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "signup") await api.signup(name, email, password); // signing up also logs you in
      else await api.login(email, password);
      router.push("/recipes");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  }

  const field = "mt-1 w-full rounded-md border-2 border-ink/15 bg-white px-3 py-2.5 focus:border-door focus:outline-none";

  return (
    <form onSubmit={submit} className="w-full max-w-sm space-y-4">
      <h1 className="text-3xl font-extrabold tracking-tight">{text.title}</h1>
      {mode === "signup" && (
        <label className="block text-sm font-semibold">Name
          <input className={field} value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name" />
        </label>
      )}
      <label className="block text-sm font-semibold">Email
        <input className={field} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
      </label>
      <label className="block text-sm font-semibold">Password
        <input className={field} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required
               minLength={mode === "signup" ? 8 : undefined} autoComplete={mode === "signup" ? "new-password" : "current-password"} />
        {mode === "signup" && <span className="mt-1 block text-xs font-normal text-ink/60">At least 8 characters.</span>}
      </label>
      <ErrorMessage message={error} />
      <button disabled={busy} className="w-full rounded-md bg-door py-3 font-semibold text-white hover:bg-door-dark disabled:opacity-60">
        {busy ? "One moment\u2026" : text.button}
      </button>
      <p className="text-sm text-ink/70">
        {text.other}{" "}
        <Link href={text.otherHref} className="font-semibold text-door underline-offset-2 hover:underline">{text.otherLabel}</Link>
      </p>
    </form>
  );
}
