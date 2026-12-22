import type { Metadata } from "next";

import { InvoicePage } from "@/components/domain/events/invoice-page";

export const metadata: Metadata = {
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

const one = (value: string | string[] | undefined) => (typeof value === "string" ? value : undefined);

export default async function EventInvoicePage({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { slug } = await params;
  const { person, member, team } = await searchParams;
  return (
    <InvoicePage
      slug={slug}
      personNumber={one(person)}
      memberId={one(member)}
      teamEntryId={one(team)}
    />
  );
}
