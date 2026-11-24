import { RouteShellNotice } from "@/components/route-shell-notice";

export default function LibraryPage() {
  return (
    <RouteShellNotice
      testId="literature-vault"
      eyebrow="UI-03 · Literature Vault"
      title="Paper Discovery, Screening & Acquisition"
      description="Inspect resolved papers, OA provenance, retraction status, and immutable PDFs for the active project."
      milestoneNote="M0 static route shell verified. Paper tables and PDF.js viewer wire in M2/M8."
    />
  );
}
