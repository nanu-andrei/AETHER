import { RouteShellNotice } from "@/components/route-shell-notice";

export default function ExperimentsPage() {
  return (
    <RouteShellNotice
      testId="experiment-laboratory"
      eyebrow="UI-05 · Experiment Laboratory"
      title="Original Research & Deterministic Recipes"
      description="Review original data inventories, approved deterministic analysis runs, metrics, uncertainty, and reproducible charts."
      milestoneNote="M0 static route shell verified. Recipe execution and ECharts panels wire in M4/M8."
    />
  );
}
