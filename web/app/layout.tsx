import type { Metadata } from "next";
import { Newsreader, Public_Sans } from "next/font/google";
import TopNav from "@/components/TopNav";
import { ReportProvider } from "@/lib/report";
import "./globals.css";

const sans = Public_Sans({ subsets: ["latin"], variable: "--font-sans", display: "swap" });
const figures = Newsreader({ subsets: ["latin"], variable: "--font-figures", display: "swap" });

export const metadata: Metadata = {
  title: "MSME Close Desk",
  description: "Year-end review of MSME supplier payments under s.37(2)(g), with every figure traced to its source.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={`${sans.variable} ${figures.variable}`}>
      <body>
        <ReportProvider>
          <TopNav />
          {children}
        </ReportProvider>
      </body>
    </html>
  );
}
