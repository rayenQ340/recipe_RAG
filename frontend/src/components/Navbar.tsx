"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Logo } from "@/components/Logo";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

const LINKS = [
  { href: "/recipes", label: "Recipes" },
  { href: "/chef", label: "Ask the chef" },
];

export function Navbar() {
  const router = useRouter();
  const pathname = usePathname();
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
        <nav aria-label="Main" className="flex gap-1 text-sm font-semibold">
          {LINKS.map((link) => {
            const active = pathname.startsWith(link.href);
            return (
              <Link key={link.href} href={link.href} aria-current={active ? "page" : undefined}
                    className={`rounded-md px-3 py-1.5 ${active ? "bg-sky text-door" : "text-ink/70 hover:text-ink"}`}>
                {link.label}
              </Link>
            );
          })}
        </nav>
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
