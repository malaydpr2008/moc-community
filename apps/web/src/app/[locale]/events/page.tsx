import type { Metadata } from "next";

import { buildPageMetadata, getBrandStrings } from "@/lib/seo/metadata";
import { EventsListClient } from "./EventsListClient";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const { isHindi, siteName } = getBrandStrings(locale);
  return buildPageMetadata({
    locale,
    path: "/events",
    title: isHindi
      ? `उत्सव एवं प्रतियोगिताएं | ${siteName}`
      : `Festivals & Events | ${siteName}`,
    description: isHindi
      ? "प्रकाशित सामुदायिक उत्सव, खेल ब्रैकेट, अंक तालिका और सांस्कृतिक कार्यक्रमों की सूची देखें।"
      : "Browse published community festivals, sports brackets, round-robin standings, and cultural event lineups.",
  });
}

export default function EventsPage() {
  return <EventsListClient />;
}
