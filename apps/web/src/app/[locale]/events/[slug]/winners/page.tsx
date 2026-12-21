import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { CategoryWinners, EventAwardsPage } from "@moc-community/api-client";
import { Award } from "lucide-react";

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
  const ta = await getTranslations("awards");
  const [winners, awards] = await Promise.all([
    fetchPublicJson<CategoryWinners[]>(`/api/v1/festivals/${encodeURIComponent(slug)}/winners/`, 30),
    fetchPublicJson<EventAwardsPage>(`/api/v1/festivals/${encodeURIComponent(slug)}/awards/`, 30),
  ]);
  const shown = awards?.awards ?? [];
  return (
    <div className="space-y-6">
      {/* Spec 018 Part D: the event's awards, once the Organizer publishes them. */}
      {shown.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-heading text-lg font-bold">{ta("publicTitle")}</h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {shown.map((a) => (
              <li key={a.id} className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50/60 p-4 dark:border-amber-800 dark:bg-amber-950/30">
                <Award className="mt-0.5 h-6 w-6 shrink-0 text-amber-600" />
                <div>
                  <p className="text-sm font-semibold text-amber-800 dark:text-amber-300">{pickField(locale, a, "title")}</p>
                  <p className="text-lg font-bold">{pickField(locale, a, "winner_name")}</p>
                  {pickField(locale, a, "note") && <p className="text-sm text-muted-foreground">{pickField(locale, a, "note")}</p>}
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
          <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
            {t("empty")}
          </div>
        )
      )}
    </div>
  );
}
