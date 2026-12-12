"use client";

// The live TrueForge session, served by TrueForge itself: subagents, the Generative UI evidence card and the
// Approve button. (The UI SDK, @truefoundry/trueforge-ui 0.189.0, loops on mount inside its store when embedded
// in Next.js 16; the stock UI is also what we fall back to on stage, so we embed it directly.)
const TRUEFORGE = process.env.NEXT_PUBLIC_TRUEFORGE_URL ?? "http://localhost:8790";

export default function Session({ sessionId, agent }: { sessionId: string | null; agent: string }) {
  const src = sessionId ? `${TRUEFORGE}/sessions/${sessionId}` : `${TRUEFORGE}/agents/${agent}`;
  return <iframe key={src} className="tf-frame" src={src} title={`TrueForge session: ${agent}`} allow="clipboard-write" />;
}
