"use client";

// The live TrueForge session, served by TrueForge itself: subagents, the Generative UI evidence card and the
// Approve button. (The UI SDK, @truefoundry/trueforge-ui 0.189.0, loops on mount inside its store when embedded
// in Next.js 16; the stock UI is also what we fall back to on stage, so we embed it directly.)
const TRUEFORGE = process.env.NEXT_PUBLIC_TRUEFORGE_URL ?? "http://localhost:8790";

export default function Session({ sessionKey }: { sessionKey: string }) {
  return (
    <iframe
      key={sessionKey}
      className="tf-frame"
      src={`${TRUEFORGE}/agents/msme-review`}
      title="TrueForge session: msme-review"
      allow="clipboard-write"
    />
  );
}
