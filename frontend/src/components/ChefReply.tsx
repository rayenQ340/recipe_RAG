import Link from "next/link";
import type { ReactNode } from "react";

import { formatMinutes, heatLabel, splitTitle } from "@/lib/recipes";
import type { ChatReply, RecipeSummary, ToolCall } from "@/lib/types";

type Cited = Map<string, { recipe: RecipeSummary; number: number }>;

/** "**bold**" and "[recipe_id]" inside a line: bold text, and numbered links to the cited recipes. */
function inline(text: string, recipes: Cited): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\[[a-z0-9_]+\])/).map((part, i) => {
    const bold = part.match(/^\*\*(.+)\*\*$/);
    if (bold) return <strong key={i}>{bold[1]}</strong>;
    const id = part.match(/^\[([a-z0-9_]+)\]$/)?.[1];
    const cited = id ? recipes.get(id) : undefined;
    if (!cited) return part;
    return (
      <Link key={i} href={`/recipes/${cited.recipe.id}`} title={cited.recipe.source}
            aria-label={`Recipe ${cited.number}: ${splitTitle(cited.recipe.title).name}`}
            className="ml-0.5 align-super text-xs font-bold text-door hover:underline">
        [{cited.number}]
      </Link>
    );
  });
}

/** The chef's text: paragraphs and simple lists, as written by the model. */
function ReplyText({ text, recipes }: { text: string; recipes: Cited }) {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) {
      blocks.push(<ul key={blocks.length} className="list-disc space-y-1 pl-5">{list.map((item, i) => <li key={i}>{inline(item, recipes)}</li>)}</ul>);
      list = [];
    }
  };
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)$/);
    if (item) list.push(item[1]);
    else {
      flush();
      if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line, recipes)}</p>);
    }
  }
  flush();
  return <div className="space-y-2 leading-relaxed">{blocks}</div>;
}

function RecipeLink({ recipe, number }: { recipe: RecipeSummary; number: number }) {
  const { name, local } = splitTitle(recipe.title);
  const facts = [recipe.time_minutes ? formatMinutes(recipe.time_minutes) : null, heatLabel(recipe.heat),
                 recipe.vegetarian ? "Vegetarian" : null].filter(Boolean).join(", ");
  return (
    <Link href={`/recipes/${recipe.id}`} className="block rounded-lg border-2 border-ink/10 bg-white p-3 hover:border-door">
      <p className="font-bold leading-snug"><span className="text-door">[{number}]</span> {name}</p>
      {local && <p className="text-sm italic text-ink/60">{local}</p>}
      <p className="mt-1 text-xs text-ink/60">{facts}</p>
      <p className="text-xs text-ink/50">{recipe.source}</p>
    </Link>
  );
}

function formatArgs(args: Record<string, unknown>): string {
  return Object.entries(args).map(([key, value]) => `${key}: ${JSON.stringify(value)}`).join(", ");
}

/** Which MCP tools the agent called to answer, with their arguments. */
function ToolTrace({ calls }: { calls: ToolCall[] }) {
  if (!calls.length) return null;
  return (
    <details className="text-sm text-ink/60">
      <summary className="cursor-pointer hover:text-ink">
        {calls.length} tool call{calls.length > 1 ? "s" : ""} to the recipe MCP server
      </summary>
      <ol className="mt-2 space-y-1">
        {calls.map((call, i) => (
          <li key={i} className="font-mono text-xs">
            <span className="font-semibold text-door">{call.tool}</span>({formatArgs(call.args)})
          </li>
        ))}
      </ol>
    </details>
  );
}

/** One answer of the chef: its text, the recipes it cites, and the tools it used. */
export function ChefReply({ reply }: { reply: ChatReply }) {
  const recipes: Cited = new Map(reply.recipes.map((recipe, i) => [recipe.id, { recipe, number: i + 1 }]));
  return (
    <div className="space-y-4">
      <ReplyText text={reply.reply} recipes={recipes} />
      {reply.recipes.length > 0 && (
        <ul className="grid gap-2 sm:grid-cols-2" aria-label="Recipes the chef cited">
          {reply.recipes.map((recipe, i) => <li key={recipe.id}><RecipeLink recipe={recipe} number={i + 1} /></li>)}
        </ul>
      )}
      <ToolTrace calls={reply.tool_calls} />
    </div>
  );
}
