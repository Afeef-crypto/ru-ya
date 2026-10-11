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

export const SENSITIVE_FLAGS = [
  { value: "none", label: "None of these" },
  { value: "prophet", label: "Involves a prophet or sacred figure" },
  { value: "death", label: "Death or the deceased" },
  { value: "blood", label: "Blood" },
  { value: "sexual", label: "Sexual content" },
  { value: "distress", label: "Severe distress" },
] as const;

export const FLOW_STEPS = [
  { id: "prepare", label: "Prepare", href: "/begin" },
  { id: "context", label: "Context", href: null },
  { id: "dream", label: "Dream", href: null },
  { id: "clarify", label: "Clarify", href: null },
  { id: "reading", label: "Reading", href: null },
] as const;

export function classificationLabel(label: string): string {
  switch (label) {
    case "ruya":
      return "Possible ruʾyā (true dream)";
    case "hulm":
      return "Possible ḥulm (from Shayṭān / disliked)";
    case "hadith_al_nafs":
      return "Possible ḥadīth al-nafs (self-talk / waking concerns)";
    default:
      return "Uncertain — needs caution";
  }
}
