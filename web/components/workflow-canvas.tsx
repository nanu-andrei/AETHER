"use client";

import React from "react";
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

export type WorkflowStageNodeData = {
  stageId: string;
  title: string;
  subtitle: string;
  status: string;
  attempts: number;
  selected: boolean;
};

export type WorkflowStageNode = Node<WorkflowStageNodeData, "stage">;

function StageNodeView({ data }: NodeProps<WorkflowStageNode>) {
  const statusStyles: Record<string, string> = {
    succeeded: "border-[var(--success)]/70 bg-[var(--surface-raised)]",
    running: "border-[var(--accent)] bg-[var(--surface-raised)] shadow-[0_0_20px_var(--accent)]/20",
    waiting_approval: "border-[var(--warning)] bg-[var(--surface-raised)]",
    waiting_quota: "border-[var(--warning)] bg-[var(--surface-raised)]",
    failed: "border-[var(--danger)] bg-[var(--surface-raised)]",
    cancelled: "border-[var(--danger)]/60 bg-[var(--surface)]",
    pending: "border-[var(--border)] bg-[var(--surface)]",
  };
  const badgeColor: Record<string, string> = {
    succeeded: "text-[var(--success)]",
    running: "text-[var(--accent)]",
    waiting_approval: "text-[var(--warning)]",
    waiting_quota: "text-[var(--warning)]",
    failed: "text-[var(--danger)]",
    cancelled: "text-[var(--danger)]",
    pending: "text-[var(--muted)]",
  };
  const cls = statusStyles[data.status] ?? statusStyles.pending;
  const badge = badgeColor[data.status] ?? badgeColor.pending;

  return (
    <div
      className={`min-w-[200px] rounded-xl border px-3.5 py-2.5 text-left transition-all ${cls} ${
        data.selected ? "ring-2 ring-[var(--focus)]" : ""
      }`}
    >
      <Handle type="target" position={Position.Left} className="!bg-[var(--accent)]" />
      <div className="flex items-center justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">
        <span>{data.stageId}</span>
        <span>{data.attempts} att</span>
      </div>
      <div className="mt-1 text-sm font-medium text-[var(--text)]">{data.title}</div>
      <div className="text-[11px] text-[var(--muted)]">{data.subtitle}</div>
      <div className={`mt-1.5 font-mono text-[11px] uppercase ${badge}`}>
        {data.status.replaceAll("_", " ")}
      </div>
      <Handle type="source" position={Position.Right} className="!bg-[var(--accent)]" />
    </div>
  );
}

const nodeTypes = { stage: StageNodeView };

export function WorkflowCanvas({
  nodes,
  edges,
  onSelectStage,
}: {
  nodes: WorkflowStageNode[];
  edges: Edge[];
  onSelectStage: (stageId: string) => void;
}) {
  return (
    <div className="h-[360px] w-full rounded-xl border border-[var(--border)] bg-[var(--bg)] overflow-hidden" aria-label="Research workflow graph">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        nodesDraggable={false}
        nodesConnectable={false}
        fitView
        onNodeClick={(_, node) => onSelectStage(node.id)}
      >
        <Background gap={24} size={1} color="var(--border)" />
        <MiniMap pannable zoomable />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
