import { RouteShellNotice } from "@/components/route-shell-notice";

export default function MemoryPage() {
  return (
    <RouteShellNotice
      testId="mnemosyne-atlas"
      eyebrow="UI-09 · Mnemosyne"
      title="Longitudinal Graph Memory & Policy Lab"
      description="Inspect revision snapshot ancestry, claim lineage, recurring issues, evaluated policy candidates, and graph rebuild health."
      milestoneNote="M0 static route shell verified (?project=... query pattern). Graph explorer wires in M6/M8."
    />
  );
}
