"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ErrorMessage } from "@/components/ErrorMessage";
import { api } from "@/lib/api";
import { printedIn, readDescription, recipeFacts, splitTitle, tileClass } from "@/lib/recipes";
import type { Recipe } from "@/lib/types";

/** How to cook one recipe: ingredients and numbered steps. */
export default function RecipePage() {
  const { id } = useParams<{ id: string }>();
  const [recipe, setRecipe] = useState<Recipe | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.recipe(id).then(setRecipe).catch((err: Error) => setError(err.message));
  }, [id]);

  if (error) return <ErrorMessage message={error} />;
  if (!recipe) return <p className="text-ink/60">Loading the recipe…</p>;

  const { name, local } = splitTitle(recipe.title);
  const { note } = readDescription(recipe.description);
  const facts = recipeFacts(recipe);

  return (
    <article>
      <Link href="/recipes" className="text-sm font-semibold text-door underline-offset-2 hover:underline">Back to recipes</Link>
      <div className={`${tileClass(recipe.id)} mt-4 h-24 rounded-xl`} aria-hidden="true" />
      <header className="mt-6 max-w-3xl">
        <h1 className="text-4xl font-extrabold leading-tight tracking-tight md:text-5xl">{name}</h1>
        {local && <p className="mt-1 text-xl italic text-ink/70">{local}</p>}
        {facts.length > 0 && <p className="mt-3 text-ink/70">{facts.join(", ")}</p>}
      </header>

      <div className="mt-8 grid gap-10 md:grid-cols-[1fr_1.6fr]">
        <section aria-labelledby="ingredients-title" className="md:sticky md:top-6 md:self-start">
          <h2 id="ingredients-title" className="text-xl font-extrabold">Ingredients</h2>
          <ul className="mt-3 divide-y divide-ink/10 rounded-xl border-2 border-ink/10 bg-white">
            {recipe.ingredients.map((item, i) => <li key={i} className="px-4 py-2.5">{item}</li>)}
          </ul>
        </section>
        <section aria-labelledby="steps-title">
          <h2 id="steps-title" className="text-xl font-extrabold">How to cook it</h2>
          <ol className="mt-3 space-y-4">
            {recipe.steps.map((step, i) => (
              <li key={i} className="grid grid-cols-[2.25rem_1fr] gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-door font-bold text-white">{i + 1}</span>
                <p className="pt-1.5 leading-relaxed">{step}</p>
              </li>
            ))}
          </ol>
          {note && <p className="mt-8 rounded-md border-l-4 border-door bg-white px-4 py-3 text-ink/80">{note}</p>}
          <p className="mt-4 text-sm text-ink/55">Source: {printedIn(recipe)}</p>
        </section>
      </div>
    </article>
  );
}
