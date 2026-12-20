"use client";

import { useState } from "react";

import { useJudgement } from "@/hooks/useJudgement";
import type { JudgeScores } from "@/lib/types";

const CRITERIA: { key: keyof Omit<JudgeScores, "reasoning">; label: string }[] = [
  { key: "faithfulness", label: "Sticks to the cookbooks" },
  { key: "relevance", label: "Answers the question" },
  { key: "constraint_adherence", label: "Uses your ingredients" },
  { key: "completeness", label: "Complete enough to cook" },
];

/** Quality score given to the answer by a second model (LLM as a judge). */
export function JudgeBadge({ queryId }: { queryId: string }) {
  const judgement = useJudgement(queryId);
  const [open, setOpen] = useState(false);

  if (!judgement || judgement.status === "pending") {
    return <p className="text-sm text-ink/60">Checking the answer&apos;s quality…</p>;
  }
  if (judgement.status === "error" || !judgement.scores || judgement.overall === null) {
    return <p className="text-sm text-ink/60">Quality check unavailable for this answer.</p>;
  }
  const { scores, overall } = judgement;
  return (
    <div className="text-sm">
      <button onClick={() => setOpen(!open)} aria-expanded={open}
              className="rounded-md bg-sky px-3 py-1.5 font-semibold text-ink hover:bg-sky/70">
        Quality {overall.toFixed(1)} / 5 {open ? "(hide details)" : "(details)"}
      </button>
      {open && (
        <div className="mt-2 max-w-md rounded-md border-2 border-ink/10 bg-white p-3">
          {CRITERIA.map(({ key, label }) => (
            <div key={key} className="flex justify-between py-0.5"><span>{label}</span><b>{scores[key]} / 5</b></div>
          ))}
          <p className="mt-2 text-ink/70">{scores.reasoning}</p>
          <p className="mt-1 text-xs text-ink/50">Checked by {judgement.judge_model}</p>
        </div>
      )}
    </div>
  );
}
