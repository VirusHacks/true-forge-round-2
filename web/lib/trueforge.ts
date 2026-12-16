// The TrueForge session itself: the agent's chat, its sub-agents and the native Approve buttons.
export const TRUEFORGE = process.env.NEXT_PUBLIC_TRUEFORGE_URL ?? "http://localhost:8790";
export const sessionUrl = (session: string | null | undefined, agent = "msme-review") =>
  session ? `${TRUEFORGE}/sessions/${session}` : `${TRUEFORGE}/agents/${agent}`;
