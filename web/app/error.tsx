"use client";

// A page that fails while drawing shows this inside the app's frame. The server is not touched, so nothing is lost there.
import Link from "next/link";
import { useEffect } from "react";
import { Head, More, Page, Section } from "@/components/ui";

export default function PageError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => { document.title = "This page stopped working | Close Desk"; console.error(error); }, [error]);
  return (
    <Page>
      <Head title="This page stopped working"
        actions={<><button type="button" className="btn primary" onClick={reset}>Try again</button><Link href="/desk" className="btn">Go to the overview</Link></>}>
        <p>Something in this page failed while it was being drawn. Nothing was lost on the server: your clients, reviews, approvals and files are as you left them. Try again, or go to the overview and come back.</p>
      </Head>
      <Section title="For whoever looks after the desk" note="Send this with a note of what you were doing.">
        <More label="Technical details">
          <pre className="au-trace code">{error.message || "No message was given."}{error.digest ? `\nReference: ${error.digest}` : ""}</pre>
        </More>
      </Section>
    </Page>
  );
}
