import type { Metadata } from "next";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { Head, Page, Section } from "@/components/ui";

export const metadata: Metadata = { title: "No page here" };

const WAYS = [
  { href: "/desk", label: "Overview", note: "Every client, and what needs you today" },
  { href: "/review", label: "Start a review", note: "Check one year of payments to small suppliers" },
  { href: "/reports", label: "Results", note: "Finished reviews, with the proof behind every figure" },
  { href: "/clients", label: "Clients", note: "Each client's books through the year" },
  { href: "/sample-audit", label: "A finished review", note: "A recorded sample you can explore without an account" },
];

export default function NotFound() {
  return (
    <Page>
      <Head title="There is no page at this address"
        actions={<><Link href="/desk" className="btn primary">Go to the overview</Link><Link href="/review" className="btn">Start a review</Link></>}>
        <p>The link may be old or mistyped. Nothing has changed in your clients or reviews.</p>
      </Head>
      <Section title="Where to go" note="The pages of the desk.">
        <nav aria-label="Pages of the desk" className="lines sheet au-ways">
          {WAYS.map((w) => (
            <Link key={w.href} href={w.href}>
              <span><b>{w.label}</b><small>{w.note}</small></span>
              <ChevronRight size={17} className="go" aria-hidden="true" />
            </Link>
          ))}
        </nav>
      </Section>
    </Page>
  );
}
