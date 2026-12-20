// Mirrors the AI service's schemas (AI/ai/schemas.py), as returned through the backend.

export type SearchMode = "name" | "ingredients";

export interface User {
  id: string;
  name: string;
  email: string;
}

/** Metadata computed at ingest (AI/ai/knowledge_base/metadata.py): used for filters and citations. */
export interface RecipeMeta {
  book: string;
  category: string;
  heat: number; // 0 (not spicy) to 5
  vegetarian: boolean;
  time_minutes: number | null;
}

export interface RecipeCardData extends RecipeMeta {
  id: string;
  title: string;
  description: string;
  ingredients_preview: string[];
  ingredient_count: number;
  step_count: number;
  source: string;
  views: number;
}

export interface Recipe extends RecipeMeta {
  id: string;
  title: string;
  description: string;
  ingredients: string[];
  ingredients_normalized: string[];
  steps: string[];
  source: string;
  views: number;
  chapter: string;
  pages: string;
  local_name: string;
  servings: string;
}

export interface SearchFilters {
  category?: string;
  book?: string;
  vegetarian?: boolean;
  max_heat?: number;
  max_time_minutes?: number;
}

export interface Facet {
  value: string;
  count: number;
}

export interface Facets {
  categories: Facet[];
  books: Facet[];
}

/** A source of the answer: the [number] in the answer text points to this recipe and book page. */
export interface Citation {
  number: number;
  recipe_id: string;
  title: string;
  book: string;
  chapter: string;
  pages: string;
  text: string;
}

export interface RecipeHit extends Recipe {
  score: number;
  matched_ingredients: string[];
  missing_ingredients: string[];
}

export interface GeneratedAnswer {
  no_match: boolean;
  recipe_name: string;
  summary: string;
  source_recipe_ids: string[];
  ingredients_used: string[];
  missing_ingredients: string[];
  substitutions: string[];
  steps: string[];
  tips: string[];
}

export interface SearchResult {
  query_id: string;
  mode: SearchMode;
  answer: GeneratedAnswer;
  recipes: RecipeHit[];
  citations: Citation[];
  trace: string[]; // LangGraph steps that ran, in order
}

export interface JudgeScores {
  reasoning: string;
  faithfulness: number;
  relevance: number;
  constraint_adherence: number;
  completeness: number;
}

export interface Judgement {
  query_id: string;
  status: "pending" | "done" | "error";
  scores: JudgeScores | null;
  overall: number | null;
  judge_model: string;
  error: string | null;
}

// ---------------------------------------------------------------- chef assistant (LangGraph agent + MCP tools)
export interface RecipeSummary {
  id: string;
  title: string;
  category: string;
  book: string;
  source: string; // "Spicy Tunisian Food, p. 12"
  time_minutes: number | null;
  heat: number;
  vegetarian: boolean;
  ingredients: string[];
  you_have: string[];
  you_still_need: string[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
}

export interface ChatReply {
  reply: string; // recipe ids in brackets, e.g. "[tn_021]", become links
  recipes: RecipeSummary[];
  tool_calls: ToolCall[];
}
