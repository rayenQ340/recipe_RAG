// Mirrors the AI service's schemas (AI/ai/schemas.py), as returned through the backend.

export type SearchMode = "name" | "ingredients";

export interface User {
  id: string;
  name: string;
  email: string;
}

export interface RecipeCardData {
  id: string;
  title: string;
  description: string;
  ingredients_preview: string[];
  ingredient_count: number;
  step_count: number;
  source: string;
  views: number;
}

export interface Recipe {
  id: string;
  title: string;
  description: string;
  ingredients: string[];
  ingredients_normalized: string[];
  steps: string[];
  source: string;
  views: number;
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
