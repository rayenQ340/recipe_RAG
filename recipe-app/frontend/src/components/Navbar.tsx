"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Logo } from "@/components/Logo";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

export function Navbar() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  async function logout() {
    await api.logout();
    router.push("/");
    router.refresh();
  }

  return (
    <header className="border-b border-ink/10 bg-white">
      <div className="mx-auto flex max-w-6xl items-center gap-4 px-6 py-4">
        <Logo href="/recipes" />
        <div className="ml-auto flex items-center gap-4 text-sm">
          {user && <span className="hidden text-ink/70 sm:inline">Hello, {user.name}</span>}
          <button onClick={logout} className="rounded-md border-2 border-ink/15 px-3 py-1.5 font-semibold hover:border-door">
            Log out
          </button>
        </div>
      </div>
    </header>
  );
}
