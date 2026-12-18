import type { Metadata } from "next";

import { buildPageMetadata, getBrandStrings } from "@/lib/seo/metadata";
import { HomePageClient } from "./HomePageClient";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const { isHindi, siteName, defaultDescription } = getBrandStrings(locale);
  return buildPageMetadata({
    locale,
    path: "/",
    title: isHindi
      ? `${siteName} — खेल एवं सांस्कृतिक पोर्टल`
      : `${siteName} — Sports & Cultural Portal`,
    description: defaultDescription,
  });
}

export default function HomePage() {
  return <HomePageClient />;
}
