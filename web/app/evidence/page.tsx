import { RouteShellNotice } from "@/components/route-shell-notice";

export default function EvidencePage() {
  return (
    <RouteShellNotice
      testId="evidence-atlas"
      eyebrow="UI-04 · Evidence Atlas"
      title="Hybrid RAG & Exact Source Provenance"
      description="Query dense+sparse hybrid retrieval with separate factual and writing-style lanes and inspect verified source spans."
      milestoneNote="M0 static route shell verified. Hybrid search and PDF span viewer wire in M1/M3/M8."
    />
  );
}
