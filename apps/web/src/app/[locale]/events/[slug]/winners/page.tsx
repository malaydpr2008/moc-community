import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { CategoryWinners, EventAwardsPage } from "@moc-community/api-client";
import { Award } from "lucide-react";

import { ChannelLine } from "@/components/domain/site/whatsapp";
import { EventPageShare } from "@/components/domain/site/invite";
import { NOTHING_BOX, PAGE_TITLE, SECTION_TITLE } from "@/components/domain/site/plain-list";
import { WinnersGrid } from "@/components/domain/site/event-bits";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { pickField } from "@/lib/pick";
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
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  const t = await getTranslations("site.winners");
  const ts = await getTranslations("site.sections");
  const ta = await getTranslations("awards");
  const [winners, awards] = await Promise.all([
    fetchPublicJson<CategoryWinners[]>(`/api/v1/festivals/${encodeURIComponent(slug)}/winners/`, 30),
    fetchPublicJson<EventAwardsPage>(`/api/v1/festivals/${encodeURIComponent(slug)}/awards/`, 30),
  ]);
  const shown = awards?.awards ?? [];
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className={PAGE_TITLE}>{ts("winners")}</h1>
        {(shown.length > 0 || Boolean(winners?.length)) && <EventPageShare page="winners" title={ts("winners")} />}
      </div>
      {/* Spec 018 Part D: the event's awards, once the Organizer publishes them. */}
      {shown.length > 0 && (
        <section className="space-y-2">
          <h2 className={SECTION_TITLE}>{ta("publicTitle")}</h2>
          <ul className="divide-y divide-border sm:grid sm:grid-cols-2 sm:gap-x-8 sm:divide-y-0">
            {shown.map((a) => (
              <li key={a.id} className="flex items-start gap-3 py-3">
                <Award className="mt-0.5 h-6 w-6 shrink-0 text-primary" />
                <div>
                  <p className="text-base text-muted-foreground">{pickField(locale, a, "title")}</p>
                  <p className="text-lg font-bold">{pickField(locale, a, "winner_name")}</p>
                  {pickField(locale, a, "note") && <p className="text-base text-muted-foreground">{pickField(locale, a, "note")}</p>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {winners?.length ? (
        <WinnersGrid winners={winners} />
      ) : (
        shown.length === 0 && (
          <p className={NOTHING_BOX}>{t("empty")}</p>
        )
      )}
      <ChannelLine text="results" />
    </div>
  );
}
