import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { MatchCodePage } from "@/components/domain/volunteers/match-code-page";

type Params = Promise<{ locale: string; itemId: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "matchCode" });
  return { title: t("title"), robots: { index: false, follow: false } };
}

export default async function ScoreThisMatchPage({ params }: { params: Params }) {
  const { itemId } = await params;
  return <MatchCodePage itemId={itemId} />;
}
