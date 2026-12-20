import Link from "next/link";

import { IngredientChips } from "@/components/IngredientChips";
import { recipeFacts, splitTitle, tileClass } from "@/lib/recipes";
import type { RecipeCardData } from "@/lib/types";

/** A recipe on the home grid: tile header, name, local name, key facts, first ingredients. */
export function RecipeCard({ recipe }: { recipe: RecipeCardData }) {
  const { name, local } = splitTitle(recipe.title);
  const facts = recipeFacts(recipe);

  return (
    <Link href={`/recipes/${recipe.id}`}
          className="group flex flex-col overflow-hidden rounded-xl border-2 border-ink/10 bg-white hover:border-door">
      <div className={`${tileClass(recipe.id)} h-16`} aria-hidden="true" />
      <div className="flex flex-1 flex-col gap-2 p-4">
        <h3 className="text-lg font-extrabold leading-snug group-hover:text-door">{name}</h3>
        {local && <p className="-mt-1 text-sm italic text-ink/65">{local}</p>}
        {facts.length > 0 && <p className="text-xs text-ink/60">{facts.join(", ")}</p>}
        {recipe.book && <p className="text-xs text-ink/50">From {recipe.book}</p>}
        <div className="mt-auto pt-2">
          <IngredientChips items={recipe.ingredients_preview} tone="neutral" />
        </div>
        <p className="text-xs text-ink/50">
          {recipe.ingredient_count} ingredients, {recipe.step_count} steps
          {recipe.views > 0 && `, opened ${recipe.views} time${recipe.views > 1 ? "s" : ""}`}
        </p>
      </div>
    </Link>
  );
}
