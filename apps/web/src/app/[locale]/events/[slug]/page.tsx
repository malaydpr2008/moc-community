import type { Metadata } from "next";

import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { FestivalHubClient } from "./FestivalHubClient";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  return buildFestivalMetadata(locale, slug);
}

export default function FestivalHubPage() {
  return <FestivalHubClient />;
}
