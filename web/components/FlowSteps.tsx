import { FLOW_STEPS } from "@/lib/labels";

type StepId = (typeof FLOW_STEPS)[number]["id"];

export function FlowSteps({ current }: { current: StepId }) {
  const idx = FLOW_STEPS.findIndex((s) => s.id === current);
  return (
    <ol className="flow-steps" aria-label="Interpretation steps">
      {FLOW_STEPS.map((step, i) => {
        const state = i < idx ? "done" : i === idx ? "current" : "todo";
        return (
          <li key={step.id} className={`flow-step flow-step-${state}`}>
            <span className="flow-dot" aria-hidden />
            <span className="flow-label">{step.label}</span>
          </li>
        );
      })}
    </ol>
  );
}
