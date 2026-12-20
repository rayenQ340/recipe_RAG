"use client";

import { useState, type FormEvent } from "react";

import { ErrorMessage } from "@/components/ErrorMessage";
import { FilterBar } from "@/components/FilterBar";
import { IngredientInput } from "@/components/IngredientInput";
import { SearchAnswer } from "@/components/SearchAnswer";
import { useSearch } from "@/hooks/useSearch";
import type { SearchFilters, SearchMode } from "@/lib/types";

const MODES: { mode: SearchMode; label: string }[] = [
  { mode: "name", label: "By name" },
  { mode: "ingredients", label: "By ingredients" },
];

/** The search block at the bottom of the recipes page, and its answer under it. */
export function SearchPanel() {
  const [mode, setMode] = useState<SearchMode>("name");
  const [query, setQuery] = useState("");
  const [ingredients, setIngredients] = useState<string[]>([]);
  const [filters, setFilters] = useState<SearchFilters>({});
  const { result, loading, error, search } = useSearch();

  const ready = mode === "name" ? query.trim().length >= 2 : ingredients.length > 0;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (ready) search(mode, mode === "name" ? query.trim() : ingredients, filters);
  }

  return (
    <section aria-labelledby="search-title" className="space-y-6">
      <form onSubmit={submit} className="rounded-2xl bg-door p-6 text-white md:p-8">
        <h2 id="search-title" className="text-2xl font-extrabold md:text-3xl">Looking for something else?</h2>
        <p className="mt-1 text-white/80">
          {mode === "name" ? "Type a dish, even half-remembered." : "List what you have. Recipes that use it come first."}
        </p>
        <div role="tablist" aria-label="Search type" className="mt-5 inline-flex rounded-lg bg-door-dark p-1">
          {MODES.map((m) => (
            <button key={m.mode} type="button" role="tab" aria-selected={mode === m.mode} onClick={() => setMode(m.mode)}
                    className={`rounded-md px-4 py-1.5 text-sm font-semibold ${mode === m.mode ? "bg-white text-door" : "text-white/80 hover:text-white"}`}>
              {m.label}
            </button>
          ))}
        </div>
        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          {mode === "name" ? (
            <input value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Recipe name"
                   placeholder="lablabi, fish couscous, makroud…"
                   className="min-h-12 flex-1 rounded-md bg-white px-4 text-ink placeholder:text-ink/45 focus:outline-none" />
          ) : (
            <IngredientInput value={ingredients} onChange={setIngredients} />
          )}
          <button disabled={!ready || loading}
                  className="min-h-12 rounded-md bg-white px-6 font-bold text-door hover:bg-sky disabled:opacity-60">
            {loading ? "Searching…" : "Search"}
          </button>
        </div>
        <FilterBar value={filters} onChange={setFilters} />
      </form>

      <ErrorMessage message={error} />
      {loading && <p className="text-ink/70">Reading the cookbooks and writing your answer…</p>}
      {result && !loading && <SearchAnswer result={result} />}
    </section>
  );
}
