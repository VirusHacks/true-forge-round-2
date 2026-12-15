import type { Metadata } from "next";
import { Public_Sans } from "next/font/google";
import Shell from "@/components/Shell";
import { AuthProvider } from "@/lib/auth";
import { ReportProvider } from "@/lib/report";
import "./globals.css";

const sans = Public_Sans({ subsets: ["latin"], variable: "--font-sans", display: "swap" });

export const metadata: Metadata = {
  title: "MSME Close Desk",
  description: "Year-end review of MSME supplier payments under s.37(2)(g), with every figure traced to its source.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={sans.variable}>
      <body>
        <AuthProvider>
          <ReportProvider>
            <Shell>{children}</Shell>
          </ReportProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
