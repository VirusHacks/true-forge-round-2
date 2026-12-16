import type { Metadata } from "next";
import { Suspense } from "react";
import Sample from "@/components/sample/Sample";

export const metadata: Metadata = {
  title: "A finished review",
  description: "Follow four bills of a recorded sample review from the files to the answer: the quotes, the dates, the rupees and the approvals.",
};

export default function SampleAuditPage() {
  return <Suspense><Sample /></Suspense>;
}
