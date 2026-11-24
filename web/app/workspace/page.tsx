import { RouteShellNotice } from "@/components/route-shell-notice";

export default function WorkspacePage() {
  return (
    <RouteShellNotice
      testId="mission-control"
      eyebrow="UI-02 · Mission Control"
      title="20-Stage LangGraph Workflow"
      description="No active project run selected. Select or create a project on Launchpad to inspect stage attempts, durable checkpoints, and SSE events."
      milestoneNote="M0 static route shell verified. Interactive React Flow DAG and live worker SSE wire in M1/M8."
    />
  );
}
