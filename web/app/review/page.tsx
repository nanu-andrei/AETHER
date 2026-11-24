import { RouteShellNotice } from "@/components/route-shell-notice";

export default function ReviewPage() {
  return (
    <RouteShellNotice
      testId="review-tribunal"
      eyebrow="UI-07 · Review Tribunal"
      title="Verification Gates & Exact-Hash Approvals"
      description="Audit open review issues, citation/numerical verification verdicts, originality overlap, and human approval hashes."
      milestoneNote="M0 static route shell verified. Approval gates and export controls wire in M5/M8."
    />
  );
}
