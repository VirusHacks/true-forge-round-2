import type { Metadata } from "next";
import { Suspense } from "react";
import ReportPage from "@/components/report/ReportPage";

export const metadata: Metadata = { title: "Result" };
export default function Page() {
  return <Suspense><ReportPage /></Suspense>;
}
