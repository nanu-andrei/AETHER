import { RouteShellNotice } from "@/components/route-shell-notice";

export default function ManuscriptPage() {
  return (
    <RouteShellNotice
      testId="manuscript-studio"
      eyebrow="UI-06 · Manuscript Studio"
      title="Structured Section Authoring & Diffs"
      description="Author claim-linked sections with AST persistence, citation consistency checks, and conflict-safe revision merges."
      milestoneNote="M0 static route shell verified. TipTap AST editor and claim inspector wire in M5/M8."
    />
  );
}
