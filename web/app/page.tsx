import type { Metadata } from "next";
import Landing from "@/components/landing/Landing";

export const metadata: Metadata = {
  title: { absolute: "Close Desk: the proof behind every supplier bill" },
  description: "Close Desk checks a year of payments to small suppliers against the papers behind them, and shows the proof for every rupee of tax.",
};
export default function Page() {
  return <Landing />;
}
