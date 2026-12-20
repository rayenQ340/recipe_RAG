"use client";

import { useEffect, useState } from "react";

import { ErrorMessage } from "@/components/ErrorMessage";
import { RecipeCard } from "@/components/RecipeCard";
import { SearchPanel } from "@/components/SearchPanel";
import { api } from "@/lib/api";
import type { RecipeCardData } from "@/lib/types";

export default function RecipesPage() {
  const [recipes, setRecipes] = useState<RecipeCardData[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.topRecipes(10).then(setRecipes).catch((err: Error) => setError(err.message));
  }, []);

  return (
    <div className="space-y-14">
      <section aria-labelledby="top-title">
        <h1 id="top-title" className="text-4xl font-extrabold tracking-tight">Top 10 recipes</h1>
        <p className="mt-1 text-ink/70">The most opened recipes. Pick one to see how to cook it.</p>
        <div className="mt-6">
          <ErrorMessage message={error} />
          {!recipes && !error && <p className="text-ink/60">Loading recipes…</p>}
          {recipes?.length === 0 && (
            <p className="text-ink/70">No recipes yet. Load them with <code>python -m ai.ingestion.ingest</code> in the AI folder.</p>
          )}
          {recipes && recipes.length > 0 && (
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {recipes.map((recipe) => <li key={recipe.id} className="flex"><RecipeCard recipe={recipe} /></li>)}
            </ul>
          )}
        </div>
      </section>

      <SearchPanel />
    </div>
  );
}
