import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "driver.js/dist/driver.css";
import Providers from "@/components/Providers";
import Shell from "@/components/Shell";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

// Anek Latin by Ek Type, Mumbai (SIL Open Font License, see app/fonts/OFL.txt): one variable file for weight and width.
const anek = localFont({
  src: "./fonts/AnekLatin.woff2",
  variable: "--font-anek",
  display: "swap",
  weight: "100 800",
  declarations: [
    { prop: "font-stretch", value: "75% 125%" },
    { prop: "ascent-override", value: "88%" },
    { prop: "descent-override", value: "22%" },
  ],
});

export const metadata: Metadata = {
  title: { default: "MSME Close Desk", template: "%s | Close Desk" },
  description: "Finds the documents that change when a small supplier's payment was due, works out the tax the law asks for, and waits for your approval.",
};
export const viewport: Viewport = { themeColor: "#9e1a16" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={anek.variable}>
      <body>
        <Providers>
          <AuthProvider>
            <Shell>{children}</Shell>
          </AuthProvider>
        </Providers>
      </body>
    </html>
  );
}
