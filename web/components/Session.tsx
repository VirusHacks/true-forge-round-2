"use client";

// The live TrueForge session, served by TrueForge itself: the agent's chat, its subagents, the Generative UI evidence
// card and the Approve buttons. It sits in a drawer beside our own paced view of the same review.
// (The UI SDK, @truefoundry/trueforge-ui 0.189.0, loops on mount inside its store when embedded in Next.js 16, so the
// stock session page is embedded directly.)
export const TRUEFORGE = process.env.NEXT_PUBLIC_TRUEFORGE_URL ?? "http://localhost:8790";

export function sessionUrl(sessionId: string | null, agent = "msme-review") {
  return sessionId ? `${TRUEFORGE}/sessions/${sessionId}` : `${TRUEFORGE}/agents/${agent}`;
}

export default function SessionDrawer({ sessionId, agent, open, attention, onToggle }: {
  sessionId: string | null; agent: string; open: boolean; attention?: boolean; onToggle: (open: boolean) => void;
}) {
  const src = sessionUrl(sessionId, agent);
  return (
    <>
      {!open && (
        <button className={`drawer-tab ${attention ? "attn" : ""}`} onClick={() => onToggle(true)} aria-label="Open the TrueForge session">
          {attention ? "⏸ Approve in TrueForge" : "TrueForge session"}
        </button>
      )}
      <aside className={`drawer ${open ? "open" : ""}`} aria-label="TrueForge session" aria-hidden={!open}>
        <header>
          <div>
            <b>TrueForge session</b>
            <small>{sessionId ? <>The agent, its subagents and the approvals · <span className="mono">{sessionId.slice(0, 18)}</span></> : "Starts when you run the review"}</small>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <a className="btn sm" href={src} target="_blank" rel="noreferrer">Open in new tab ↗</a>
            <button className="btn sm" onClick={() => onToggle(false)} aria-label="Close">✕</button>
          </div>
        </header>
        {attention && (
          <div className="alert hold" style={{ borderRadius: 0 }}>
            <span>⏸</span><span><b>Your approval is needed.</b> Scroll to the evidence card in the chat and approve the payment batch and the MSME-1 filing.</span>
          </div>
        )}
        {open && <iframe key={src} src={src} title="TrueForge session" allow="clipboard-write" />}
      </aside>
    </>
  );
}
