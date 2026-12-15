"use client";

import * as Tooltip from "@radix-ui/react-tooltip";
import { Toaster } from "sonner";

export default function Providers({ children }: { children: React.ReactNode }) {
  return (
    <Tooltip.Provider delayDuration={200} skipDelayDuration={120}>
      {children}
      <Toaster richColors position="bottom-right" closeButton />
    </Tooltip.Provider>
  );
}
