import type { Metadata } from "next";

import { buildPageMetadata, getBrandStrings } from "@/lib/seo/metadata";
import { CasualPageClient } from "./CasualPageClient";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const { isHindi, siteName } = getBrandStrings(locale);
  return buildPageMetadata({
    locale,
    path: "/casual",
    title: isHindi ? `कैज़ुअल खेल | ${siteName}` : `Casual Play | ${siteName}`,
    description: isHindi
      ? "कैरम, शतरंज, बैडमिंटन, टेबल टेनिस और क्रिकेट के मैत्रीपूर्ण मैच और परिणाम देखें।"
      : "Browse and log friendly community matches across Carrom, Chess, Badminton, Table Tennis, and Cricket.",
  });
}

export default function CasualBoardPage() {
  return <CasualPageClient />;
}
