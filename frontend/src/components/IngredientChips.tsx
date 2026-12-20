const TONES = {
  have: "bg-olive/10 text-olive",
  missing: "bg-harissa/10 text-harissa",
  neutral: "bg-sky/60 text-ink",
};

export function IngredientChips({ items, tone }: { items: string[]; tone: keyof typeof TONES }) {
  if (!items.length) return null;
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((item, i) => (
        <li key={`${item}-${i}`} className={`rounded-full px-2.5 py-0.5 text-xs ${TONES[tone]}`}>{item}</li>
      ))}
    </ul>
  );
}
