// Small helpers to display recipe data.
import type { RecipeMeta } from "@/lib/types";

/** "Grilled Pepper and Tomato Salad (Salade mechouia)" -> { name: "Grilled Pepper...", local: "Salade mechouia" } */
export function splitTitle(title: string): { name: string; local: string | null } {
  const match = title.match(/^(.*?)\s*\(([^()]+)\)\s*$/);
  return match ? { name: match[1], local: match[2] } : { name: title, local: null };
}

/** The three tile colours, picked from the recipe id so a recipe always keeps the same colour. */
export function tileClass(id: string): string {
  const sum = [...id].reduce((total, char) => total + char.charCodeAt(0), 0);
  return ["tiles", "tiles tiles-red", "tiles tiles-olive"][sum % 3];
}

/** "Heat 3/5 Serves 4 Time: 40 min | Tip: ..." -> facts ["Heat 3/5", "Serves 4", "40 min"] and the tip. */
export function readDescription(description: string): { facts: string[]; note: string } {
  const [head, ...rest] = description.split(" | ");
  const facts = [
    head.match(/Heat \d\/5/)?.[0],
    head.match(/(Serves|Makes) [^|]*?(?= Time:|$)/)?.[0]?.trim(),
    head.match(/Time: ([^|]+)/)?.[1]?.trim(),
  ].filter((f): f is string => Boolean(f));
  const note = facts.length ? rest.join(" ").replace(/^Tip:\s*/, "") : description;
  return { facts, note };
}

/** 90 -> "1 h 30", 45 -> "45 min". */
export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} h${rest ? ` ${String(rest).padStart(2, "0")}` : ""}`;
}

export function heatLabel(heat: number): string {
  return heat === 0 ? "Not spicy" : `Heat ${heat}/5`;
}

/** Short facts from the metadata: ["Soup", "45 min", "Heat 2/5", "Vegetarian"]. */
export function recipeFacts(recipe: RecipeMeta & { servings?: string }): string[] {
  const category = recipe.category ? recipe.category[0].toUpperCase() + recipe.category.slice(1) : null;
  return [
    category,
    recipe.servings || null,
    recipe.time_minutes ? formatMinutes(recipe.time_minutes) : null,
    heatLabel(recipe.heat),
    recipe.vegetarian ? "Vegetarian" : null,
  ].filter((f): f is string => Boolean(f));
}

/** "Spicy Tunisian Food, Soups, page 12" : where the recipe is printed. */
export function printedIn(recipe: { book: string; chapter: string; pages: string; source: string }): string {
  const pages = recipe.pages ? `${recipe.pages.includes("-") ? "pages" : "page"} ${recipe.pages}` : null;
  return [recipe.book || recipe.source, recipe.chapter || null, pages].filter(Boolean).join(", ");
}
