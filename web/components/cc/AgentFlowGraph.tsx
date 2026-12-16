"use client";

// Simple, scannable React Flow execution graph ("How it ran") with explicit step numbers,
// unmistakable directional arrows + order labels on every edge, and rich detail popups on click.
import {
  Background,
  BackgroundVariant,
  BaseEdge,
  Controls,
  EdgeLabelRenderer,
  getSmoothStepPath,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  useReactFlow,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  Clock as ClockIcon,
  Download,
  ExternalLink,
  PenLine,
  X,
} from "lucide-react";
import Link from "next/link";
import { memo, useEffect, useMemo, useState } from "react";
import { Dialog } from "@/components/Dialog";
import { Cite } from "@/components/Evidence";
import { StatusIcon } from "@/components/icons";
import { Note, plural, STATUS } from "@/components/ui";
import { clock, day, inr, type Report } from "@/lib/api";
import type { Agent, Supplier } from "@/lib/investigation";
import { refusalLines, seconds } from "@/lib/plain";
import type { Live } from "@/lib/useInvestigation";
import { Inspector } from "./Side";
import "@/app/styles/flow.css";

type Tone = "ok" | "warn" | "bad" | "person" | "idle";
type NodeKind = "intake" | "orchestrator" | "supplier" | "loose_agent" | "compute" | "verify" | "approval" | "verdict";
type Port = "t" | "b" | "l" | "r";

type FlowNodeData = {
  kind: NodeKind;
  step: string;
  order: number;
  title: string;
  subtitle: string;
  tone: Tone;
  ports: Port[];
  startedAt?: number;
  endedAt?: number;
  offsetLabel?: string;
  supplierId?: string;
  thread?: string;
  reportEntityId?: string;
};

type FlowEdgeData = {
  label: string;
  tone: Tone;
  arrowDir: "right" | "down";
};

type FlowNode = Node<FlowNodeData, "stageNode">;
type FlowEdge = Edge<FlowEdgeData, "orderedEdge">;

const NODE_W = 244;
const NODE_H = 84;

const TONE_HEX: Record<Tone, string> = {
  ok: "#22c55e",
  warn: "#f59e0b",
  bad: "#ef4444",
  person: "#a78bfa",
  idle: "#64748b",
};

const EDGE_COLOR: Record<Tone, string> = {
  ok: "#34d399",
  warn: "#fbbf24",
  bad: "#f87171",
  person: "#c084fc",
  idle: "#7c8aa3",
};

function BadgeIcon({ tone }: { tone: Tone }) {
  if (tone === "ok") return <Check size={13} strokeWidth={2.6} aria-hidden="true" />;
  if (tone === "warn") return <AlertTriangle size={13} strokeWidth={2.2} aria-hidden="true" />;
  if (tone === "bad") return <X size={13} strokeWidth={2.6} aria-hidden="true" />;
  if (tone === "person") return <PenLine size={12} strokeWidth={2.3} aria-hidden="true" />;
  return <ClockIcon size={12} strokeWidth={2.2} aria-hidden="true" />;
}

const StageNode = memo(function StageNode({ data, selected }: NodeProps<FlowNode>) {
  const has = (p: Port) => data.ports.includes(p);
  return (
    <div className={`rf-node st-${data.tone} ${selected ? "selected" : ""}`} title="Click to inspect full details">
      <Handle id="t" type="target" position={Position.Top} className={has("t") ? "" : "rf-h-off"} isConnectable={false} />
      <Handle id="l" type="target" position={Position.Left} className={has("l") ? "" : "rf-h-off"} isConnectable={false} />
      <div className="rf-node-top">
        <div className="rf-node-left">
          <span className={`rf-step st-${data.tone}`}>{data.step}</span>
          <h4 className="rf-node-title">{data.title}</h4>
        </div>
        <span className={`rf-node-badge st-${data.tone}`} aria-label={data.tone}>
          <BadgeIcon tone={data.tone} />
        </span>
      </div>
      <p className="rf-node-sub">{data.subtitle}</p>
      <Handle id="r" type="source" position={Position.Right} className={has("r") ? "" : "rf-h-off"} isConnectable={false} />
      <Handle id="b" type="source" position={Position.Bottom} className={has("b") ? "" : "rf-h-off"} isConnectable={false} />
    </div>
  );
});

const OrderedEdge = memo(function OrderedEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style,
  markerEnd,
  data,
}: EdgeProps<FlowEdge>) {
  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: 14,
    offset: 26,
  });
  const tone = data?.tone ?? "idle";
  const color = EDGE_COLOR[tone];
  const arrowPoints = data?.arrowDir === "right"
    ? `${targetX - 11},${targetY - 6} ${targetX - 1},${targetY} ${targetX - 11},${targetY + 6}`
    : `${targetX - 6},${targetY - 11} ${targetX},${targetY - 1} ${targetX + 6},${targetY - 11}`;

  return (
    <>
      <BaseEdge id={id} path={edgePath} markerEnd={markerEnd} style={style} />
      {/* Explicit SVG arrowhead polygon at the target port so arrows are always crisp & unmistakable */}
      <polygon points={arrowPoints} fill={color} stroke="#080a0e" strokeWidth={0.8} />
      {data?.label && (
        <EdgeLabelRenderer>
          <div
            className={`rf-edge-lbl st-${tone} nodrag nopan`}
            style={{
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
            }}
          >
            {data.label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
});

const NODE_TYPES = { stageNode: StageNode };
const EDGE_TYPES = { orderedEdge: OrderedEdge };

function AutoFit({ count }: { count: number }) {
  const { fitView } = useReactFlow();
  useEffect(() => {
    const id = requestAnimationFrame(() => fitView({ padding: 0.18, duration: 240 }));
    return () => cancelAnimationFrame(id);
  }, [count, fitView]);
  return null;
}

function escXml(s: string) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function portXY(n: FlowNode, p: string | null | undefined): [number, number] {
  const { x, y } = n.position;
  if (p === "l") return [x, y + NODE_H / 2];
  if (p === "r") return [x + NODE_W, y + NODE_H / 2];
  if (p === "t") return [x + NODE_W / 2, y];
  return [x + NODE_W / 2, y + NODE_H];
}

function downloadSvg(nodes: FlowNode[], edges: FlowEdge[], title: string) {
  if (!nodes.length) return;
  const pad = 56;
  const minX = Math.min(...nodes.map((n) => n.position.x)) - pad;
  const minY = Math.min(...nodes.map((n) => n.position.y)) - pad;
  const maxX = Math.max(...nodes.map((n) => n.position.x + NODE_W)) + pad;
  const maxY = Math.max(...nodes.map((n) => n.position.y + NODE_H)) + pad;
  const W = Math.max(680, maxX - minX);
  const H = Math.max(420, maxY - minY + 34);
  const byId = new Map(nodes.map((n) => [n.id, n]));

  const edgePaths = edges.map((e) => {
    const a = byId.get(e.source), b = byId.get(e.target);
    if (!a || !b) return "";
    const [ax, ay] = portXY(a, e.sourceHandle);
    const [bx, by] = portXY(b, e.targetHandle);
    const x1 = ax - minX, y1 = ay - minY + 34, x2 = bx - minX, y2 = by - minY + 34;
    const stroke = EDGE_COLOR[e.data?.tone ?? "idle"];
    const horiz = e.sourceHandle === "r" && e.targetHandle === "l";
    const d = horiz
      ? `M ${x1} ${y1} L ${x2} ${y2}`
      : `M ${x1} ${y1} L ${x1} ${(y1 + y2) / 2} L ${x2} ${(y1 + y2) / 2} L ${x2} ${y2}`;
    const arrow = horiz
      ? `${x2 - 10},${y2 - 5} ${x2 - 1},${y2} ${x2 - 10},${y2 + 5}`
      : `${x2 - 5},${y2 - 10} ${x2},${y2 - 1} ${x2 + 5},${y2 - 10}`;
    return `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="2" stroke-dasharray="6 5"/><polygon points="${arrow}" fill="${stroke}"/>`;
  }).join("\n");

  const boxes = nodes.map((n) => {
    const x = n.position.x - minX, y = n.position.y - minY + 34;
    const col = TONE_HEX[n.data.tone];
    const sub = n.data.subtitle.slice(0, 66) + (n.data.subtitle.length > 66 ? "…" : "");
    return `
      <g transform="translate(${x},${y})">
        <rect width="${NODE_W}" height="${NODE_H}" rx="10" fill="#0d1016" stroke="${col}" stroke-opacity="0.8" stroke-width="1.5"/>
        <circle cx="${NODE_W - 20}" cy="22" r="9" fill="${col}" fill-opacity="0.22" stroke="${col}" stroke-width="1.2"/>
        <text x="15" y="27" fill="#f4f7fc" font-family="system-ui,sans-serif" font-size="13" font-weight="600">${escXml(`${n.data.step}. ${n.data.title}`.slice(0, 28))}</text>
        <text x="15" y="51" fill="#a7b4c8" font-family="system-ui,sans-serif" font-size="11.5">${escXml(sub.slice(0, 34))}</text>
        <text x="15" y="67" fill="#a7b4c8" font-family="system-ui,sans-serif" font-size="11.5">${escXml(sub.slice(34, 68))}</text>
      </g>`;
  }).join("\n");

  const svg = `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
  <rect width="100%" height="100%" fill="#080a0e"/>
  <text x="24" y="30" fill="#f4f7fc" font-family="system-ui,sans-serif" font-size="16" font-weight="600">${escXml(title)}</text>
  ${edgePaths}
  ${boxes}
</svg>`;
  const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "close-desk-agent-flow.svg";
  a.click();
  URL.revokeObjectURL(url);
}

function makeEdge(
  id: string,
  source: string,
  target: string,
  tone: Tone,
  label: string,
  opts: { sourceHandle?: Port; targetHandle?: Port; animated?: boolean } = {},
): FlowEdge {
  const color = EDGE_COLOR[tone];
  const sourceHandle = opts.sourceHandle ?? "b";
  const targetHandle = opts.targetHandle ?? "t";
  return {
    id,
    source,
    target,
    sourceHandle,
    targetHandle,
    type: "orderedEdge",
    animated: opts.animated ?? false,
    style: { stroke: color, strokeWidth: 2.2, strokeDasharray: "6 5" },
    markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
    data: {
      label,
      tone,
      arrowDir: sourceHandle === "r" && targetHandle === "l" ? "right" : "down",
    },
  };
}

function fmtOffset(t0: number | undefined, at: number | undefined): string | undefined {
  if (t0 == null || at == null || at < t0) return undefined;
  const s = (at - t0) / 1000;
  return `+${s < 10 ? s.toFixed(1) : Math.round(s)}s`;
}

function buildGraph(live: Live, report?: Report): { nodes: FlowNode[]; edges: FlowEdge[] } {
  const { view, activity, brief, run } = live;
  const nodes: FlowNode[] = [];
  const edges: FlowEdge[] = [];

  const GAP_X = 310;
  const GAP_Y = 176;
  const t0 = view.started;

  // Gather every sub-agent / flagged supplier sorted in true chronological launch order!
  const suppliers = [...view.suppliers].sort((a, b) => {
    const ta = a.agent?.began ?? a.agent?.started ?? Number.MAX_SAFE_INTEGER;
    const tb = b.agent?.began ?? b.agent?.started ?? Number.MAX_SAFE_INTEGER;
    return ta - tb || a.name.localeCompare(b.name);
  });
  const looseAgents = [...view.agents]
    .filter((a) => !suppliers.some((s) => s.agent === a || a.suppliers.includes(s.id)))
    .sort((a, b) => (a.began ?? a.started) - (b.began ?? b.started));
  const fallbackEntities = !suppliers.length && !looseAgents.length && report
    ? report.entities.filter((e) => e.recorded)
    : [];

  type SubItem = {
    id: string;
    data: FlowNodeData;
    active: boolean;
    inLabel: string;
    outLabel: string;
  };
  const subItems: SubItem[] = [];

  const letter = (i: number) => (i < 26 ? String.fromCharCode(97 + i) : String(i + 1));

  suppliers.forEach((s, idx) => {
    const a = s.agent;
    const step = `3${letter(idx)}`;
    const off = fmtOffset(t0, a?.began ?? a?.started);
    const tone: Tone = s.state === "recorded" ? "ok"
      : s.state === "failed" ? "bad"
        : s.state === "corrected" || s.state === "reading" ? "warn"
          : "idle";
    const subtitle = s.state === "recorded"
      ? (s.changes.length
        ? `${plural(s.changes.length, "bill")} updated · ${plural(s.quotes.length, "quote")}`
        : `Confirmed · ${plural(s.quotes.length, "quote")}`)
      : s.state === "corrected"
        ? "Sent back — re-reading"
        : s.state === "failed"
          ? "Stopped without facts"
          : a ? a.now : "Waiting for sub-agent";
    subItems.push({
      id: `sup-${s.id}`,
      active: s.state === "reading" || s.state === "corrected",
      inLabel: off ? `${step} · ${off}` : `Spawn ${step}`,
      outLabel: s.state === "recorded" ? (s.quotes.length ? `${s.quotes.length}q →` : "facts →")
        : s.state === "corrected" ? "retry" : s.state === "failed" ? "failed" : "reading",
      data: {
        kind: "supplier",
        step,
        order: 300 + idx,
        title: s.name,
        subtitle,
        tone,
        ports: ["t", "b"],
        startedAt: a?.began ?? a?.started,
        endedAt: a?.ended,
        offsetLabel: off,
        supplierId: s.id,
        thread: a?.thread,
      },
    });
  });

  looseAgents.forEach((a, idx) => {
    const pos = subItems.length;
    const step = `3${letter(pos)}`;
    const off = fmtOffset(t0, a.began ?? a.started);
    const tone: Tone = a.state === "done" ? "ok" : a.state === "failed" ? "bad" : a.state === "working" ? "warn" : "idle";
    subItems.push({
      id: `ag-${a.thread}`,
      active: a.state === "working",
      inLabel: off ? `${step} · ${off}` : `Spawn ${step}`,
      outLabel: a.state === "done" ? "done →" : a.state === "failed" ? "error" : "working",
      data: {
        kind: "loose_agent",
        step,
        order: 300 + pos,
        title: a.title || `Sub-agent ${idx + 1}`,
        subtitle: a.state === "working" ? a.now : "Finished reading",
        tone,
        ports: ["t", "b"],
        startedAt: a.began ?? a.started,
        endedAt: a.ended,
        offsetLabel: off,
        thread: a.thread,
      },
    });
  });

  fallbackEntities.forEach((e, idx) => {
    const step = `3${letter(idx)}`;
    subItems.push({
      id: `rep-${e.id}`,
      active: false,
      inLabel: `Spawn ${step}`,
      outLabel: "facts →",
      data: {
        kind: "supplier",
        step,
        order: 300 + idx,
        title: e.name || e.id,
        subtitle: "Facts verified & recorded",
        tone: "ok",
        ports: ["t", "b"],
        reportEntityId: e.id,
      },
    });
  });

  const MAX_PER_ROW = 4;
  const cols = Math.max(2, Math.min(MAX_PER_ROW, subItems.length || 2));
  const totalWidth = (cols - 1) * GAP_X + NODE_W;
  const centerX = totalWidth / 2;
  const pairGap = 350;
  const pairLeftX = centerX - pairGap / 2 - NODE_W / 2;
  const pairRightX = centerX + pairGap / 2 - NODE_W / 2;

  const t = report?.timings ?? activity?.timings ?? {};
  const docsCount = Number(t.pdfs ?? 0) + Number(t.images ?? 0) + Number(t.emails ?? 0);
  const settledCount = brief?.settled?.length ?? (report ? report.entities.filter((e) => !e.recorded).length : 0);

  // ---- Step 1 & Step 2: Case Prepared ──▶ Main Agent ----
  const intakeTone: Tone = view.loaded.state === "done" || report ? "ok" : view.loaded.state === "running" ? "warn" : "idle";
  nodes.push({
    id: "intake",
    type: "stageNode",
    position: { x: pairLeftX, y: 0 },
    data: {
      kind: "intake",
      step: "1",
      order: 100,
      title: "Case Prepared",
      subtitle: t.total_ms != null
        ? `${plural(docsCount, "doc")} linked · ${settledCount} settled`
        : "Reads rows, PDFs & emails",
      tone: intakeTone,
      ports: ["r"],
      startedAt: t0,
      endedAt: view.loaded.at,
      offsetLabel: "+0.0s",
    },
  });

  const main = view.main;
  const activeAgents = view.agents.filter((a) => a.state === "working" && !a.queued).length;
  const orchTone: Tone = main
    ? main.state === "failed" ? "bad" : main.state === "working" ? "warn" : "ok"
    : report ? "ok" : view.phase === "starting" ? "warn" : "idle";
  nodes.push({
    id: "orchestrator",
    type: "stageNode",
    position: { x: pairRightX, y: 0 },
    data: {
      kind: "orchestrator",
      step: "2",
      order: 200,
      title: "Main Agent",
      subtitle: subItems.length
        ? (activeAgents > 0 ? `${plural(activeAgents, "sub-agent")} active now` : `Spawned ${plural(subItems.length, "sub-agent")}`)
        : "No sub-agents needed",
      tone: orchTone,
      ports: ["l", "b"],
      startedAt: main?.started,
      endedAt: main?.ended,
      offsetLabel: fmtOffset(t0, main?.started),
      thread: main?.thread ?? "main",
    },
  });

  edges.push(makeEdge(
    "e-intake-orch",
    "intake",
    "orchestrator",
    intakeTone,
    "1 → 2 · Brief",
    { sourceHandle: "r", targetHandle: "l", animated: orchTone === "warn" },
  ));

  // ---- Step 3a..3z: Every spawned sub-agent with explicit fan-out & fan-in arrows ----
  const subRows = subItems.length ? Math.ceil(subItems.length / MAX_PER_ROW) : 0;
  subItems.forEach((item, idx) => {
    const r = Math.floor(idx / MAX_PER_ROW);
    const c = idx % MAX_PER_ROW;
    const itemsInRow = r === subRows - 1 ? subItems.length - r * MAX_PER_ROW : MAX_PER_ROW;
    const rowWidth = (itemsInRow - 1) * GAP_X + NODE_W;
    const rowStartX = centerX - rowWidth / 2;
    nodes.push({
      id: item.id,
      type: "stageNode",
      position: { x: rowStartX + c * GAP_X, y: (r + 1) * GAP_Y },
      data: item.data,
    });
    edges.push(makeEdge(
      `e-orch-${item.id}`,
      "orchestrator",
      item.id,
      item.data.tone,
      item.inLabel,
      { sourceHandle: "b", targetHandle: "t", animated: item.active },
    ));
  });

  const calcRow = subRows + 1;

  // ---- Step 4 & Step 5: Calculate Rules ──▶ Oracle & Quote Check ----
  const compTone: Tone = view.compute.state === "done" || report ? "ok"
    : view.compute.state === "running" ? "warn"
      : view.compute.state === "refused" ? "bad" : "idle";
  const verTone: Tone = view.verify.state === "done" || report ? "ok"
    : view.verify.state === "running" ? "warn"
      : view.verify.state === "refused" ? "bad" : "idle";

  nodes.push({
    id: "compute",
    type: "stageNode",
    position: { x: pairLeftX, y: calcRow * GAP_Y },
    data: {
      kind: "compute",
      step: "4",
      order: 400,
      title: "Calculate Rules",
      subtitle: compTone === "ok"
        ? (view.compute.ms != null ? `Calculated in ${view.compute.ms} ms` : "Statutory rules applied")
        : compTone === "warn" ? "Calculating every bill…" : "Waiting for facts",
      tone: compTone,
      ports: ["t", "r"],
      endedAt: view.compute.at,
      offsetLabel: fmtOffset(t0, view.compute.at),
    },
  });

  nodes.push({
    id: "verify",
    type: "stageNode",
    position: { x: pairRightX, y: calcRow * GAP_Y },
    data: {
      kind: "verify",
      step: "5",
      order: 500,
      title: "Oracle & Quote Check",
      subtitle: verTone === "ok"
        ? "Oracle agreed · quotes verified"
        : verTone === "warn" ? "Checking quotes & oracle…" : "Pending calculation",
      tone: verTone,
      ports: ["l", "b"],
      endedAt: view.verify.at,
      offsetLabel: fmtOffset(t0, view.verify.at),
    },
  });

  if (subItems.length) {
    subItems.forEach((item) => {
      const eTone: Tone = item.data.tone === "ok" ? (compTone === "idle" ? "ok" : compTone) : item.data.tone;
      edges.push(makeEdge(
        `e-${item.id}-compute`,
        item.id,
        "compute",
        eTone,
        item.outLabel,
        { sourceHandle: "b", targetHandle: "t", animated: compTone === "warn" },
      ));
    });
  } else {
    edges.push(makeEdge(
      "e-orch-compute",
      "orchestrator",
      "compute",
      compTone,
      "2 → 4 · Rules",
      { sourceHandle: "b", targetHandle: "t", animated: compTone === "warn" },
    ));
  }

  edges.push(makeEdge(
    "e-compute-verify",
    "compute",
    "verify",
    verTone,
    "4 → 5 · Verify",
    { sourceHandle: "r", targetHandle: "l", animated: verTone === "warn" },
  ));

  // ---- Step 6 & Step 7: Your Approval ──▶ Final Verdict ----
  const appTone: Tone = view.pay.state === "done" && view.file.state === "done"
    ? "ok"
    : view.pay.state === "declined" || view.file.state === "declined" || view.pay.state === "failed" || view.file.state === "failed"
      ? "bad"
      : view.pay.state === "asked" || view.file.state === "asked"
        ? "person"
        : view.pay.state === "done" || (report && report.ledger.length > 0)
          ? "ok"
          : "idle";

  const card = report?.ui.card ?? run?.result?.card;
  const calc = (view.compute.state === "done" ? view.compute.data?.result : undefined) as { disallowed_total?: number; status_counts?: Record<string, number> } | undefined;
  const num = (s?: string) => (s ? Number(s.replace(/[^\d-]/g, "")) : undefined);
  const disallowed = num(card?.kpis["Disallowed total"]) ?? calc?.disallowed_total ?? brief?.first_pass?.disallowed_total;
  const held = (card?.status_counts ?? calc?.status_counts ?? brief?.first_pass?.status_counts)?.HELD ?? 0;
  const ready = view.phase === "done" || !!report || ["verified", "released"].includes(activity?.stage ?? "");
  const declined = view.pay.state === "declined" || view.file.state === "declined";
  const verdictTone: Tone = view.phase === "failed"
    ? "bad"
    : !ready
      ? "idle"
      : declined
        ? "warn"
        : "ok";

  const finalRow = calcRow + 1;
  nodes.push({
    id: "approval",
    type: "stageNode",
    position: { x: pairLeftX, y: finalRow * GAP_Y },
    data: {
      kind: "approval",
      step: "6",
      order: 600,
      title: "Your Approval",
      subtitle: appTone === "person" ? "Waiting in TrueForge"
        : appTone === "ok" ? "Approved & sealed"
          : appTone === "bad" ? "Declined" : "Payment batch & MSME-1",
      tone: appTone,
      ports: ["t", "r"],
      startedAt: view.pay.asked ?? view.file.asked,
      endedAt: view.file.at ?? view.pay.at,
      offsetLabel: fmtOffset(t0, view.pay.asked ?? view.pay.at),
    },
  });

  nodes.push({
    id: "verdict",
    type: "stageNode",
    position: { x: pairRightX, y: finalRow * GAP_Y },
    data: {
      kind: "verdict",
      step: "7",
      order: 700,
      title: "Final Verdict",
      subtitle: ready
        ? `${disallowed != null ? `${inr(disallowed)} disallowed` : "Audit ready"}${held ? ` · ${held} held` : ""}`
        : "Pending verification",
      tone: verdictTone,
      ports: ["l"],
      endedAt: view.ended,
      offsetLabel: fmtOffset(t0, view.ended ?? view.ready),
    },
  });

  edges.push(makeEdge(
    "e-verify-approval",
    "verify",
    "approval",
    appTone,
    "5 → 6 · Gate",
    { sourceHandle: "b", targetHandle: "t", animated: appTone === "person" },
  ));
  edges.push(makeEdge(
    "e-approval-verdict",
    "approval",
    "verdict",
    verdictTone,
    "6 → 7 · Release",
    { sourceHandle: "r", targetHandle: "l", animated: ready && view.phase !== "done" },
  ));

  return { nodes, edges };
}

export default function AgentFlowGraph({ live, report, title = "How it ran", onOpenSession }: {
  live: Live;
  report?: Report;
  title?: string;
  onOpenSession?: () => void;
}) {
  const { nodes, edges } = useMemo(() => buildGraph(live, report), [live, report]);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const orderedNodes = useMemo(() => [...nodes].sort((a, b) => a.data.order - b.data.order), [nodes]);
  const selIndex = selectedId ? orderedNodes.findIndex((n) => n.id === selectedId) : -1;
  const selected = selIndex >= 0 ? orderedNodes[selIndex] : null;
  const prevNode = selIndex > 0 ? orderedNodes[selIndex - 1] : null;
  const nextNode = selIndex >= 0 && selIndex < orderedNodes.length - 1 ? orderedNodes[selIndex + 1] : null;

  const { view, activity } = live;
  const activeCount = view.agents.filter((a) => a.state === "working" && !a.queued).length;
  const subCount = nodes.filter((n) => n.data.kind === "supplier" || n.data.kind === "loose_agent").length;
  const pillTone: Tone = view.phase === "done" || report ? "ok"
    : view.phase === "failed" ? "bad"
      : view.phase === "approval" ? "person"
        : activeCount > 0 || view.phase === "reading" || view.phase === "calculating" || view.phase === "verifying" ? "warn"
          : "idle";
  const pillText = report
    ? `Completed · ${plural(subCount, "sub-agent")}`
    : view.phase === "done" ? `Finished · ${plural(subCount, "sub-agent")}`
      : activeCount > 0 ? `Live · ${plural(activeCount, "agent")} working`
        : view.phase === "approval" ? "Waiting for approval"
          : plural(subCount, "sub-agent");

  const selSupplier: Supplier | undefined = selected?.data.supplierId
    ? view.suppliers.find((s) => s.id === selected.data.supplierId)
    : undefined;
  const selAgent: Agent | undefined = selSupplier?.agent
    ?? (selected?.data.thread ? [view.main, ...view.agents].find((a) => a?.thread === selected.data.thread) : undefined);

  const tall = subCount > 4;
  const runId = report?.id ?? activity?.run;

  return (
    <section className="rf-shell" aria-label={title}>
      <header className="rf-head">
        <div className="rf-head-left">
          <h3>{title}</h3>
          <span className={`rf-pill ${pillTone}`}>{pillText}</span>
        </div>
        <div className="rf-head-actions">
          <button
            type="button"
            className="rf-btn"
            onClick={() => downloadSvg(nodes, edges, title)}
          >
            <Download size={14} aria-hidden="true" />
            Download Diagram
          </button>
        </div>
      </header>

      <div className={`rf-canvas ${tall ? "tall" : ""}`}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          edgeTypes={EDGE_TYPES}
          onNodeClick={(_ev, node) => setSelectedId(node.id)}
          fitView
          fitViewOptions={{ padding: 0.18 }}
          minZoom={0.35}
          maxZoom={1.6}
          elevateEdgesOnSelect
          proOptions={{ hideAttribution: false }}
        >
          <Background variant={BackgroundVariant.Dots} gap={20} size={1.2} color="#1f2533" />
          <AutoFit count={nodes.length} />
          <Controls showInteractive />
          <MiniMap
            pannable
            zoomable
            nodeColor={(n) => TONE_HEX[(n.data as FlowNodeData)?.tone ?? "idle"]}
            maskColor="rgb(10 14 22 / 0.25)"
          />
        </ReactFlow>
      </div>

      <footer className="rf-legend">
        <span><i className="rf-dot ok" /> Done</span>
        <span><i className="rf-dot warn" /> Active / Held</span>
        <span><i className="rf-dot bad" /> Error / Refused</span>
        <span><i className="rf-dot person" /> Approval</span>
        <span style={{ marginLeft: "auto" }}>Follow numbered arrows (1 → 7) · click any node for full details</span>
      </footer>

      <Dialog
        open={!!selected}
        onClose={() => setSelectedId(null)}
        kind="mid"
        width={660}
        title={selected ? `Step ${selected.data.step} · ${selected.data.title}` : "Details"}
        sub={selected?.data.subtitle}
        footer={selected ? (
          <>
            <button type="button" className="btn" disabled={!prevNode} onClick={() => prevNode && setSelectedId(prevNode.id)}>
              <ArrowLeft size={14} aria-hidden="true" /> {prevNode ? `Step ${prevNode.data.step}` : "Start"}
            </button>
            <button type="button" className="btn" disabled={!nextNode} onClick={() => nextNode && setSelectedId(nextNode.id)}>
              {nextNode ? `Step ${nextNode.data.step}` : "End"} <ArrowRight size={14} aria-hidden="true" />
            </button>
            <button type="button" className="btn primary" onClick={() => setSelectedId(null)}>Close</button>
          </>
        ) : undefined}
      >
        {selected && (
          <NodePopup
            node={selected}
            allNodes={orderedNodes}
            live={live}
            report={report}
            supplier={selSupplier}
            agent={selAgent}
            runId={runId}
            onJump={setSelectedId}
            onOpenSession={onOpenSession}
            close={() => setSelectedId(null)}
          />
        )}
      </Dialog>
    </section>
  );
}

function NodePopup({ node, allNodes, live, report, supplier, agent, runId, onJump, onOpenSession, close }: {
  node: FlowNode;
  allNodes: FlowNode[];
  live: Live;
  report?: Report;
  supplier?: Supplier;
  agent?: Agent;
  runId?: string | null;
  onJump: (id: string) => void;
  onOpenSession?: () => void;
  close: () => void;
}) {
  const { view, activity, brief, run } = live;
  const d = node.data;
  const duration = d.startedAt && d.endedAt && d.endedAt >= d.startedAt ? seconds(d.endedAt - d.startedAt) : null;

  const banner = (
    <div className="rf-pop-banner">
      <span>Order: <b>Step {d.step}</b></span>
      {d.offsetLabel && <span>Started: <b>{d.offsetLabel}</b></span>}
      {d.startedAt && <span>At: <b>{clock(new Date(d.startedAt).toISOString())}</b></span>}
      {duration && <span>Duration: <b>{duration}</b></span>}
    </div>
  );

  // 1. Main Agent Orchestrator -> show every spawned sub-agent in exact launch order + full Inspector
  if (d.kind === "orchestrator") {
    const subs = allNodes.filter((n) => n.data.kind === "supplier" || n.data.kind === "loose_agent");
    return (
      <div className="rf-pop">
        {banner}
        <dl className="rf-pop-kpis">
          <div className="rf-pop-kpi"><dt>Sub-agents spawned</dt><dd>{subs.length}</dd></div>
          <div className="rf-pop-kpi"><dt>Peak parallel agents</dt><dd>{view.peak || (subs.length ? 1 : 0)}</dd></div>
          <div className="rf-pop-kpi"><dt>Models used</dt><dd className="code">{view.models.join(", ") || "Default"}</dd></div>
          <div className="rf-pop-kpi"><dt>Tokens / Cost</dt><dd>{view.tokens ? view.tokens.toLocaleString("en-IN") : "–"}{view.cost != null ? ` · $${view.cost < 0.01 ? view.cost.toFixed(4) : view.cost.toFixed(3)}` : ""}</dd></div>
        </dl>
        {subs.length > 0 && (
          <div>
            <h4 className="cl-h3">Spawned sub-agents (in execution order)</h4>
            <div className="rf-pop-list">
              {subs.map((s) => (
                <button key={s.id} type="button" className="rf-pop-jump" onClick={() => onJump(s.id)}>
                  <span><b>Step {s.data.step} · {s.data.title}</b> <small>— {s.data.subtitle}</small></span>
                  <small>{s.data.offsetLabel ?? "Inspect →"}</small>
                </button>
              ))}
            </div>
          </div>
        )}
        {agent && <Inspector view={view} agent={agent} />}
      </div>
    );
  }

  // 2. Supplier or Loose Sub-agent node -> full Inspector popup (quotes, files, flags, refusals, tool steps, routing)
  if ((d.kind === "supplier" || d.kind === "loose_agent") && (supplier || agent)) {
    const rt = report?.routing?.filter((r) => supplier && r.entity === supplier.id) ?? [];
    return (
      <div className="rf-pop">
        {banner}
        {rt.length > 0 && (
          <dl className="rf-pop-kpis">
            <div className="rf-pop-kpi"><dt>Router model</dt><dd className="code">{rt.at(-1)?.model}</dd></div>
            <div className="rf-pop-kpi"><dt>Risk / Materiality</dt><dd>{[rt.at(-1)?.risk_class, rt.at(-1)?.materiality].filter(Boolean).join(" · ") || "Standard"}</dd></div>
          </dl>
        )}
        {supplier && supplier.refusals.length > 0 && supplier.state !== "corrected" && (
          <Note tone="hold" title={`Corrected after ${plural(supplier.refusals.length, "refusal")}`}>
            {refusalLines(supplier.refusals.at(-1)).join(". ")}
          </Note>
        )}
        <Inspector view={view} supplier={supplier} agent={agent} />
      </div>
    );
  }

  // 3. Fallback supplier entity from completed report
  if (d.kind === "supplier" && d.reportEntityId && report) {
    const ent = report.entities.find((e) => e.id === d.reportEntityId);
    const invs = report.result.invoices.filter((i) => i.vendor_id === d.reportEntityId);
    const rt = report.routing?.find((r) => r.entity === d.reportEntityId);
    return (
      <div className="rf-pop">
        {banner}
        {ent && (
          <Note tone="ok" title={ent.name || ent.id}>
            <p>Flags investigated: {ent.flags || "Document check"}.</p>
            {rt && <p>Model: <span className="code">{rt.model}</span> · Cost ${rt.cost_usd?.toFixed(4) ?? "0.0000"}</p>}
          </Note>
        )}
        {invs.length > 0 && (
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>Invoice</th><th>Status</th><th className="r">Amount</th></tr></thead>
              <tbody>
                {invs.map((inv) => (
                  <tr key={inv.invoice_no}>
                    <td className="code">{inv.invoice_no}</td>
                    <td><StatusIcon status={inv.status} size={14} /> {STATUS[inv.status]?.label ?? inv.status}</td>
                    <td className="r num">{inr(inv.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    );
  }

  // 4. Case Prepared
  if (d.kind === "intake") {
    const t = report?.timings ?? activity?.timings ?? {};
    const settled = brief?.settled ?? [];
    const flagged = view.suppliers.length || (report ? report.entities.filter((e) => e.recorded).length : 0);
    return (
      <div className="rf-pop">
        {banner}
        <dl className="rf-pop-kpis">
          <div className="rf-pop-kpi"><dt>Ledger &amp; GRN rows</dt><dd>{Number(t.rows ?? 0).toLocaleString("en-IN")}</dd></div>
          <div className="rf-pop-kpi"><dt>Documents indexed</dt><dd>{Number(t.pdfs ?? 0) + Number(t.images ?? 0) + Number(t.emails ?? 0)}</dd></div>
          <div className="rf-pop-kpi"><dt>Ingest duration</dt><dd>{t.total_ms != null ? `${Number(t.total_ms).toLocaleString("en-IN")} ms` : "–"}</dd></div>
          <div className="rf-pop-kpi"><dt>Triage split</dt><dd>{settled.length || (report ? report.entities.filter((e) => !e.recorded).length : 0)} deterministic · {flagged} AI</dd></div>
        </dl>
        {brief?.graph && (
          <Note tone="info" title="Evidence graph">
            {`${plural(brief.graph.links, "link")} across ${plural(brief.graph.documents, "document")}${brief.graph.unlinked_documents ? `. ${plural(brief.graph.unlinked_documents, "unlinked document")} kept out of agent packs.` : "."}`}
          </Note>
        )}
        {settled.length > 0 && (
          <div>
            <h4 className="cl-h3">Settled deterministically without AI ({settled.length})</h4>
            <ul className="settled-list">
              {settled.slice(0, 24).map((s) => (
                <li key={s.id}><span>{s.row.vendor_name || s.id}</span></li>
              ))}
            </ul>
          </div>
        )}
      </div>
    );
  }

  // 5. Calculate Rules / Oracle & Quote Check
  if (d.kind === "compute" || d.kind === "verify") {
    const step = d.kind === "compute" ? view.compute : view.verify;
    const hash = activity?.hash ?? report?.ui.findings_hash;
    const card = report?.ui.card ?? run?.result?.card;
    const counts = card?.status_counts ?? (view.compute.data?.result as { status_counts?: Record<string, number> } | undefined)?.status_counts;
    return (
      <div className="rf-pop">
        {banner}
        <dl className="rf-pop-kpis">
          <div className="rf-pop-kpi"><dt>Tool</dt><dd className="code">{d.kind === "compute" ? "compute_review" : "verify_findings"}</dd></div>
          <div className="rf-pop-kpi"><dt>Status / Attempts</dt><dd>{step.state} ({step.tries || 1}x)</dd></div>
          <div className="rf-pop-kpi"><dt>Duration</dt><dd>{step.ms != null ? `${step.ms} ms` : "–"}</dd></div>
          {hash && <div className="rf-pop-kpi"><dt>Findings SHA-256</dt><dd className="code">{hash.slice(0, 14)}…</dd></div>}
        </dl>
        {step.said && <Note tone={step.state === "refused" ? "bad" : "info"} title="Harness output">{step.said}</Note>}
        {counts && (
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>Invoice outcome</th><th className="r">Count</th></tr></thead>
              <tbody>
                {Object.entries(counts).map(([k, v]) => (
                  <tr key={k}><td><StatusIcon status={k} size={14} /> {STATUS[k]?.label ?? k}</td><td className="r num">{v}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    );
  }

  // 6. Your Approval / Final Verdict
  const card = report?.ui.card ?? run?.result?.card;
  const hash = activity?.hash ?? report?.ui.findings_hash;
  const quotes = view.suppliers.flatMap((s) => s.quotes.slice(0, 2)).slice(0, 6);
  return (
    <div className="rf-pop">
      {banner}
      <dl className="rf-pop-kpis">
        <div className="rf-pop-kpi"><dt>Disallowed total</dt><dd>{card?.kpis["Disallowed total"] ?? "Pending"}</dd></div>
        <div className="rf-pop-kpi"><dt>Extra tax effect</dt><dd>{card?.kpis["Tax effect"] ?? "Pending"}</dd></div>
        <div className="rf-pop-kpi"><dt>s.16 interest (memo)</dt><dd>{card?.kpis["s.16 interest owed (memo)"] ?? "Pending"}</dd></div>
        <div className="rf-pop-kpi"><dt>Payment batch / MSME-1</dt><dd>{`${view.pay.state} / ${view.file.state}`}</dd></div>
      </dl>
      {hash && (
        <Note tone="info" title="Sealed findings hash">
          Approvals are bound to <span className="code">{hash}</span> so no figure can drift between verification and release.
        </Note>
      )}
      {card?.statutory_return && (
        <Note tone="info" title="Form MSME-1 summary">
          {`${plural(card.statutory_return.items, "overdue bill")} (${inr(card.statutory_return.total_due)} due). Due by ${day(card.statutory_return.due_by)}.`}
        </Note>
      )}
      {quotes.length > 0 && (
        <div className="stack" style={{ gap: 8 }}>
          <h4 className="cl-h3">Verified citations</h4>
          {quotes.map((q, i) => (
            <div key={i} className="found-q">
              <b>{q.fact}</b>
              <p><q className="quote-mark">{q.quote}</q></p>
              <Cite c={{ doc_id: q.doc_id, page: q.page, quote: q.quote, fact: q.fact }} />
            </div>
          ))}
        </div>
      )}
      <div className="row">
        {onOpenSession && (view.pay.state === "asked" || view.file.state === "asked") && (
          <button type="button" className="btn person" onClick={() => { close(); onOpenSession(); }}>
            <PenLine size={15} aria-hidden="true" /> Approve in TrueForge
          </button>
        )}
        {runId && (
          <>
            <Link className="btn primary" href={`/report?run=${encodeURIComponent(runId)}`}>
              Open full report <ExternalLink size={14} aria-hidden="true" />
            </Link>
            <Link className="btn" href={`/report?run=${encodeURIComponent(runId)}&tab=audit`}>
              Open audit pack
            </Link>
          </>
        )}
      </div>
    </div>
  );
}
