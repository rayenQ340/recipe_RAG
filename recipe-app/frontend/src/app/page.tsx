import Link from "next/link";
import { cookies } from "next/headers";

import { Logo } from "@/components/Logo";

const WAYS_TO_SEARCH = [
  { title: "By name, even misspelled", text: "Type \u201cmakroud\u201d or \u201cshakshuka\u201d and get the right dish." },
  { title: "By what you have", text: "List your ingredients: recipes that use them come first, with what you\u2019d still need to buy." },
  { title: "Answers you can check", text: "Every answer comes from the cookbooks, cites its recipes, and gets a quality score from a second model." },
];

export default async function HomePage() {
  const loggedIn = (await cookies()).has("access_token");

  return (
    <main>
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Logo />
        <nav className="flex items-center gap-3 text-sm font-semibold">
          {loggedIn ? (
            <Link href="/recipes" className="rounded-md bg-door px-4 py-2 text-white hover:bg-door-dark">
              Open my recipes
            </Link>
          ) : (
            <>
              <Link href="/login" className="rounded-md px-4 py-2 hover:bg-sky">Log in</Link>
              <Link href="/signup" className="rounded-md bg-door px-4 py-2 text-white hover:bg-door-dark">Sign up</Link>
            </>
          )}
        </nav>
      </header>

      <section className="mx-auto grid max-w-6xl items-stretch gap-10 px-6 pb-16 pt-8 md:grid-cols-[1.1fr_0.9fr]">
        <div className="flex flex-col justify-center">
          <h1 className="text-5xl font-extrabold leading-[1.02] tracking-tight md:text-7xl">
            Cook something Tunisian tonight.
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-ink/75">
            Home recipes from Tunisian cookbooks, from Kairouan&apos;s makroudh to Kerkennah octopus couscous.
            Search them by name, or tell us what&apos;s in your kitchen and we&apos;ll find what you can make with it.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href={loggedIn ? "/recipes" : "/signup"}
                  className="rounded-md bg-door px-6 py-3 text-base font-semibold text-white hover:bg-door-dark">
              {loggedIn ? "Open my recipes" : "Create a free account"}
            </Link>
            {!loggedIn && (
              <Link href="/login" className="rounded-md border-2 border-ink/15 px-6 py-3 text-base font-semibold hover:border-door">
                I already have an account
              </Link>
            )}
          </div>
        </div>

        <div className="tiles relative min-h-80 overflow-hidden rounded-[28px]" aria-hidden="true">
          <div className="absolute bottom-6 left-6 right-6 rounded-xl bg-white p-5 shadow-[0_10px_0_0_rgba(20,34,74,0.25)]">
            <p className="text-sm text-ink/60">You have: dates, semolina, honey</p>
            <p className="mt-1 text-2xl font-extrabold">Date-Filled Semolina Diamonds</p>
            <p className="text-sm italic text-ink/70">Makroudh, Kairouan</p>
            <div className="mt-3 flex flex-wrap gap-1.5 text-xs">
              {["date", "semolina", "honey"].map((i) => (
                <span key={i} className="rounded-full bg-olive/10 px-2.5 py-1 text-olive">{i}</span>
              ))}
              <span className="rounded-full bg-harissa/10 px-2.5 py-1 text-harissa">+ orange blossom water</span>
            </div>
          </div>
        </div>
      </section>

      <section className="border-t border-ink/10 bg-white">
        <div className="mx-auto grid max-w-6xl gap-8 px-6 py-12 md:grid-cols-3">
          {WAYS_TO_SEARCH.map((way) => (
            <div key={way.title}>
              <h2 className="text-lg font-extrabold">{way.title}</h2>
              <p className="mt-2 leading-relaxed text-ink/70">{way.text}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
