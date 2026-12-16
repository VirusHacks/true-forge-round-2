import type { Metadata } from "next";
import { Suspense } from "react";
import ClientView from "@/components/clients/ClientView";
import { Loading, Page } from "@/components/ui";

export const metadata: Metadata = { title: "Client" };
export default function Client() {
  return (
    <Suspense fallback={<Page><Loading label="Opening the client's file" mid /></Page>}>
      <ClientView />
    </Suspense>
  );
}
