"use client";

import { MotionConfig } from "motion/react";
import { Toaster } from "sonner";

export default function Providers({ children }: { children: React.ReactNode }) {
  return (
    <MotionConfig reducedMotion="user" transition={{ duration: 0.36, ease: [0.2, 0.75, 0.15, 1] }}>
      {children}
      <Toaster position="bottom-right" closeButton offset={{ bottom: 20 }} mobileOffset={{ bottom: 84 }}
        toastOptions={{ classNames: { toast: "toast", title: "toast-t", description: "toast-d" } }} />
    </MotionConfig>
  );
}
