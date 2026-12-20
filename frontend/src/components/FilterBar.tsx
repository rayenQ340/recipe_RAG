"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Facets, SearchFilters } from "@/lib/types";

const TIMES = [
  { label: "Any time", value: undefined },
  { label: "Under 30 min", value: 30 },
  { label: "Under 1 hour", value: 60 },
  { label: "Under 2 hours", value: 120 },
];
const HEATS = [
  { label: "Any heat", value: undefined },
  { label: "Not spicy", value: 0 },
  { label: "Mild (up to 2/5)", value: 2 },
  { label: "Medium (up to 3/5)", value: 3 },
];

const selectClass = "min-h-10 rounded-md border border-white/30 bg-door-dark px-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-white";

/** Metadata filters under the search box: dish type, cooking time, heat, vegetarian. */
export function FilterBar({ value, onChange }: { value: SearchFilters; onChange: (f: SearchFilters) => void }) {
  const [facets, setFacets] = useState<Facets | null>(null);

  useEffect(() => {
    api.facets().then(setFacets).catch(() => setFacets(null)); // without facets, the dish filter is hidden
  }, []);

  const set = (patch: SearchFilters) => onChange({ ...value, ...patch });
  const numberOrUndefined = (v: string) => (v === "" ? undefined : Number(v));

  return (
    <fieldset className="mt-4 flex flex-wrap items-center gap-2">
      <legend className="sr-only">Filters</legend>
      {facets && (
        <select aria-label="Type of dish" value={value.category ?? ""} className={selectClass}
                onChange={(e) => set({ category: e.target.value || undefined })}>
          <option value="">Any dish</option>
          {facets.categories.map((c) => (
            <option key={c.value} value={c.value}>{c.value[0].toUpperCase() + c.value.slice(1)} ({c.count})</option>
          ))}
        </select>
      )}
      <select aria-label="Cooking time" value={value.max_time_minutes ?? ""} className={selectClass}
              onChange={(e) => set({ max_time_minutes: numberOrUndefined(e.target.value) })}>
        {TIMES.map((t) => <option key={t.label} value={t.value ?? ""}>{t.label}</option>)}
      </select>
      <select aria-label="Heat" value={value.max_heat ?? ""} className={selectClass}
              onChange={(e) => set({ max_heat: numberOrUndefined(e.target.value) })}>
        {HEATS.map((h) => <option key={h.label} value={h.value ?? ""}>{h.label}</option>)}
      </select>
      <label className="flex min-h-10 cursor-pointer items-center gap-2 rounded-md px-2 text-sm">
        <input type="checkbox" checked={value.vegetarian ?? false} className="h-4 w-4 accent-white"
               onChange={(e) => set({ vegetarian: e.target.checked || undefined })} />
        Vegetarian
      </label>
    </fieldset>
  );
}
