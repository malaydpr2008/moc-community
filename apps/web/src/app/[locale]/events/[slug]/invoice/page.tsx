import type { Metadata } from "next";

import { InvoicePage } from "@/components/domain/events/invoice-page";

export const metadata: Metadata = {
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default async function EventInvoicePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <InvoicePage slug={slug} />;
}
