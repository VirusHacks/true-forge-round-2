"use client";

import { useState } from "react";
import Register from "@/components/Register";
import Session from "@/components/Session";
import Shelf from "@/components/Shelf";
import type { CaseInfo } from "@/lib/api";


export default function Desk() {
  const [loaded, setLoaded] = useState<CaseInfo | null>(null);
  return (
    <main className="desk">
      <Shelf onLoaded={setLoaded} />
      <section className="session" aria-label="Review session">
        <div className="hint">
          {loaded
            ? <>Send <kbd>Run the year-end MSME review for this case.</kbd> You approve the payment batch here.</>
            : "Load a case on the left first."}
        </div>
        <div className="chat"><Session sessionKey={loaded?.case ?? "none"} /></div>
      </section>
      <Register caseKey={loaded?.case ?? ""} />
    </main>
  );
}
