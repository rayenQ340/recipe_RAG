"use client";

import { useState, type KeyboardEvent } from "react";

/** Type an ingredient, press Enter or a comma: it becomes a removable chip. */
export function IngredientInput({ value, onChange }: { value: string[]; onChange: (items: string[]) => void }) {
  const [draft, setDraft] = useState("");

  function add() {
    const item = draft.trim().toLowerCase();
    if (item && !value.includes(item)) onChange([...value, item]);
    setDraft("");
  }

  function onKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      add();
    } else if (event.key === "Backspace" && !draft && value.length) {
      onChange(value.slice(0, -1));
    }
  }

  return (
    <div className="flex min-h-12 flex-1 flex-wrap items-center gap-2 rounded-md bg-white px-2 py-1.5">
      {value.map((item) => (
        <span key={item} className="flex items-center gap-1 rounded-full bg-sky px-3 py-1 text-sm text-ink">
          {item}
          <button type="button" onClick={() => onChange(value.filter((i) => i !== item))}
                  aria-label={`Remove ${item}`} className="px-0.5 font-bold hover:text-harissa">×</button>
        </span>
      ))}
      <input value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={onKey} onBlur={add}
             aria-label="Add an ingredient" placeholder={value.length ? "Add another" : "eggs, spinach, feta\u2026 then Enter"}
             className="min-w-40 flex-1 bg-transparent px-1 py-1 text-ink placeholder:text-ink/45 focus:outline-none" />
    </div>
  );
}
