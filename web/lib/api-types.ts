/** Mirrors the Pydantic models in src/ru_ya/models. */

export type SessionState =
  | "created"
  | "questionnaire_complete"
  | "awaiting_followups"
  | "ready_to_conclude"
  | "concluded"
  | "refused";

export interface Questionnaire {
  dreamer_state: string;
  dream_time: string;
  repetition: string;
  waking_emotion: string;
  locale_context?: string | null;
}

export interface FollowUpQuestion {
  slot: string;
  prompt_en: string;
  prompt_ar: string;
  options: { value: string; label_en: string; label_ar: string }[];
}

export interface SessionSnapshot {
  id: string;
  state: SessionState;
  language: string;
  understood: string[];
  follow_up_round: number;
  pending_follow_ups: FollowUpQuestion[];
  expires_at: string;
}

export type Agreement = "agree" | "differ" | "single" | "none";

export interface Citation {
  rule_id: string;
  symbol: string;
  meaning: string;
  conditions: {
    text: string;
    status: "met" | "contradicted" | "unknown";
    because: string | null;
  }[];
  polarity: "good" | "bad" | "mixed" | "neutral";
  quote: string;
  quote_en: string | null;
  /** False for the published translations of the Qur'an and hadith. */
  machine_translated: boolean;
  /** The verse the scholar cites. */
  evidence: string | null;
  /** "vol. 12, p. 220", or the verse or hadith number. */
  locator: string | null;
  edition: string | null;
  /** Where the verse or hadith can be read online. */
  url: string | null;
  title: string;
  title_en: string;
  author_en: string;
  /** 1 is revelation; higher numbers rank lower. */
  reliability_tier: number;
  school: "revelation" | "salafi" | "sunni" | "sufi" | "unverified";
  school_label: string;
  /** Whom the book is quoting, if not its author. */
  reported_from: string | null;
  one_dreamer: boolean;
  author_note: string | null;
  caution: string | null;
  attribution_note: string | null;
  grave: boolean;
}

export interface SymbolReading {
  symbol: string;
  user_quote: string;
  central: boolean;
  applies: Citation[];
  general: Citation[];
  open: Citation[];
  independent_sources: number;
  agreement: Agreement;
}

export interface ConclusionPayload {
  abstained: boolean;
  refused: boolean;
  degraded: boolean;
  message: string | null;
  notices: string[];
  overview: { text: string; rule_ids: string[] }[];
  readings: SymbolReading[];
  unmatched: string[];
  nature: {
    label: "glad_tidings" | "disliked_dream" | "own_thoughts" | "uncertain";
    indicators: { points_to: string; because: string; narration_id: string }[];
  };
  adab: { text: string; rule_ids: string[] } | null;
  narrations: {
    narration_id: string;
    reference: string;
    grade: string;
    text_ar: string;
    text_en: string;
  }[];
  strength: {
    match: "strong" | "partial" | "weak" | "none";
    agreement: Agreement;
    independent_sources: number;
    detail: "complete" | "partial" | "sparse";
  };
}

export interface SourceInfo {
  book_id: string;
  /** 1 is revelation; higher numbers rank lower. */
  rank: number;
  school: Citation["school"];
  school_label: string;
  author_en: string;
  died_hijri: number | null;
  title_en: string;
  title: string;
  genre: string;
  edition: string | null;
  author_note: string | null;
  attribution_note: string | null;
  license: string | null;
  source_url: string | null;
  /** 0 when the book is known but has not been read yet. */
  interpretations: number;
  examples: number;
  symbols: number;
  reported: { who: string; interpretations: number }[];
}

export interface SourceList {
  total: number;
  ranking_basis: string;
  sources: SourceInfo[];
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000/api/v1";
