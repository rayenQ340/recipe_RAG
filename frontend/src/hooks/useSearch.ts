"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import type { SearchFilters, SearchMode, SearchResult } from "@/lib/types";

/** State of one search: running, error, last result. */
export function useSearch() {
  const [result, setResult] = useState<SearchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function search(mode: SearchMode, value: string | string[], filters: SearchFilters = {}) {
    setLoading(true);
    setError(null);
    try {
      setResult(await api.search(mode, value, filters));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "The search failed. Try again.");
    } finally {
      setLoading(false);
    }
  }

  return { result, loading, error, search };
}
