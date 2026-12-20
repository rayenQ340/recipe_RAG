// Small helpers to display recipe data.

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
