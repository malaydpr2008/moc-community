import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { CategoryWinners } from "@moc-community/api-client";

import { WinnersGrid } from "@/components/domain/site/event-bits";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "winners", title: t("winners") });
}

export default async function EventWinnersPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const t = await getTranslations("site.winners");
  const winners =
    (await fetchPublicJson<CategoryWinners[]>(
      `/api/v1/festivals/${encodeURIComponent(slug)}/winners/`,
      30,
    )) ?? [];
  if (!winners.length) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
        {t("empty")}
      </div>
    );
  }
  return <WinnersGrid winners={winners} />;
}
