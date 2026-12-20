import Link from "next/link";

import { IngredientChips } from "@/components/IngredientChips";
import { JudgeBadge } from "@/components/JudgeBadge";
import { splitTitle } from "@/lib/recipes";
import type { SearchResult } from "@/lib/types";

/** The generated answer, the recipes it is based on, and its quality score. */
export function SearchAnswer({ result }: { result: SearchResult }) {
  const { answer, recipes } = result;

  if (answer.no_match) {
    return (
      <section className="rounded-xl border-2 border-ink/10 bg-white p-6">
        <h3 className="text-xl font-extrabold">Nothing in the cookbooks matches that</h3>
        <p className="mt-1 text-ink/70">{answer.summary} Try another name, or fewer ingredients.</p>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <article className="rounded-xl border-2 border-ink/10 bg-white p-6">
        <h3 className="text-2xl font-extrabold">{answer.recipe_name}</h3>
        <p className="mt-1 max-w-3xl text-ink/75">{answer.summary}</p>

        <div className="mt-5 grid gap-6 md:grid-cols-[1fr_1.5fr]">
          <div>
            <h4 className="font-extrabold">Ingredients</h4>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {answer.ingredients_used.map((item, i) => <li key={i}>{item}</li>)}
            </ul>
            {answer.missing_ingredients.length > 0 && (
              <div className="mt-4">
                <h4 className="text-sm font-extrabold text-harissa">You&apos;ll also need</h4>
                <div className="mt-1.5"><IngredientChips items={answer.missing_ingredients} tone="missing" /></div>
              </div>
            )}
            {answer.substitutions.length > 0 && (
              <div className="mt-4">
                <h4 className="text-sm font-extrabold">Swaps</h4>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-ink/75">
                  {answer.substitutions.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
            )}
          </div>
          <div>
            <h4 className="font-extrabold">How to cook it</h4>
            <ol className="mt-2 list-decimal space-y-2 pl-5">
              {answer.steps.map((step, i) => <li key={i} className="pl-1 leading-relaxed">{step}</li>)}
            </ol>
            {answer.tips.length > 0 && <p className="mt-4 rounded-md bg-sky/50 px-3 py-2 text-sm">{answer.tips.join(" ")}</p>}
          </div>
        </div>
        <div className="mt-6 border-t border-ink/10 pt-4"><JudgeBadge queryId={result.query_id} /></div>
      </article>

      {recipes.length > 0 && (
        <section>
          <h3 className="font-extrabold">Recipes this answer is based on</h3>
          <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {recipes.map((recipe) => {
              const { name, local } = splitTitle(recipe.title);
              const cited = answer.source_recipe_ids.includes(recipe.id);
              return (
                <li key={recipe.id}>
                  <Link href={`/recipes/${recipe.id}`}
                        className={`block h-full rounded-lg border-2 bg-white p-3 hover:border-door ${cited ? "border-door/50" : "border-ink/10"}`}>
                    <p className="font-bold leading-snug">{name}</p>
                    {local && <p className="text-sm italic text-ink/60">{local}</p>}
                    {result.mode === "ingredients" ? (
                      <div className="mt-2 space-y-1.5">
                        <IngredientChips items={recipe.matched_ingredients} tone="have" />
                        <IngredientChips items={recipe.missing_ingredients} tone="missing" />
                      </div>
                    ) : (
                      cited && <p className="mt-1 text-xs text-door">Used for the answer</p>
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
