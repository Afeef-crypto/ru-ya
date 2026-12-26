import type { ConclusionPayload } from "./api-types";

/** Human-readable copy for questionnaire enums (English UI). */

export const DREAMER_STATE = [
  { value: "wudu", label: "In a state of wuḍūʾ / spiritual calm" },
  { value: "grief", label: "Grief or mourning" },
  { value: "illness", label: "Illness or physical weakness" },
  { value: "anxiety", label: "Anxiety or worry" },
  { value: "pregnancy", label: "Pregnancy" },
  { value: "neutral", label: "Neutral / ordinary state" },
  { value: "other", label: "Other" },
] as const;

export const DREAM_TIME = [
  { value: "last_third_night", label: "Last third of the night" },
  { value: "after_fajr", label: "After Fajr / early morning" },
  { value: "nap", label: "Daytime nap" },
  { value: "other_night", label: "Other time at night" },
  { value: "unknown", label: "Not sure" },
] as const;

export const REPETITION = [
  { value: "once", label: "Once" },
  { value: "recurring", label: "Recurring (same dream)" },
  { value: "same_theme", label: "Similar theme, different scenes" },
] as const;

export const WAKING_EMOTION = [
  { value: "fear", label: "Fear" },
  { value: "joy", label: "Joy / relief" },
  { value: "confusion", label: "Confusion" },
  { value: "calm", label: "Calm" },
  { value: "distress", label: "Distress" },
  { value: "other", label: "Other" },
] as const;

export const FLOW_STEPS = [
  { id: "prepare", label: "Prepare", href: "/begin" },
  { id: "context", label: "Context", href: null },
  { id: "dream", label: "Dream", href: null },
  { id: "clarify", label: "Clarify", href: null },
  { id: "reading", label: "Reading", href: null },
] as const;

type Strength = ConclusionPayload["strength"];

export const NATURE: Record<ConclusionPayload["nature"]["label"], string> = {
  glad_tidings: "What you told us points towards a good dream (ruʾyā)",
  disliked_dream: "What you told us points towards a disliked dream (ḥulm)",
  own_thoughts: "What you told us points towards your own waking thoughts",
  uncertain: "Not clear from what you told us",
};

export const MATCH: Record<Strength["match"], string> = {
  strong: "Strong: the books address the main things in your dream, as they happened",
  partial: "Partial: the books address some of what happened, not all of it",
  weak: "Weak: the books only give general meanings for what you saw",
  none: "None",
};

export const DETAIL: Record<Strength["detail"], string> = {
  complete: "Complete: nothing you left out would change the reading",
  partial: "Partial: some details you did not give could change it",
  sparse: "Sparse: there was little detail to compare",
};

export function agreementLabel(s: Pick<Strength, "agreement" | "independent_sources">): string {
  switch (s.agreement) {
    case "agree":
      return `${s.independent_sources} independent sources point the same way`;
    case "differ":
      return s.independent_sources > 1
        ? "The sources differ, so read both sides"
        : "One source, which gives both good and bad meanings";
    case "single":
      return "One independent source only";
    default:
      return "Nothing to compare";
  }
}
