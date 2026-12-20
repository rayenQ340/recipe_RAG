"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Judgement } from "@/lib/types";

/** The judge scores each answer in the background: poll until its result is in. */
export function useJudgement(queryId: string | null) {
  const [judgement, setJudgement] = useState<Judgement | null>(null);

  useEffect(() => {
    if (!queryId) return;
    let cancelled = false;
    let attempts = 0;
    let timer: ReturnType<typeof setTimeout>;
    setJudgement(null);

    const poll = async () => {
      attempts += 1;
      try {
        const result = await api.judgement(queryId);
        if (cancelled) return;
        setJudgement(result);
        if (result.status !== "pending") return;
      } catch {
        if (cancelled) return;
      }
      if (attempts < 20) timer = setTimeout(poll, 2000);
    };
    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [queryId]);

  return judgement;
}
