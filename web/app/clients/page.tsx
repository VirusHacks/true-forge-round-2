import type { Metadata } from "next";
import { Suspense } from "react";
import ClientList from "@/components/clients/ClientList";
import { Loading, Page } from "@/components/ui";

export const metadata: Metadata = { title: "Clients" };
export default function Clients() {
  return (
    <Suspense fallback={<Page><Loading label="Opening your clients" mid /></Page>}>
      <ClientList />
    </Suspense>
  );
}
