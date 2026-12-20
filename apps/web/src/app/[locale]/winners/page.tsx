import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { WinnersPage } from "@moc-community/api-client";

import { ShareButton } from "@/components/domain/ShareButton";
import { WinnersGrid } from "@/components/domain/site/event-bits";
import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { cn } from "@/lib/utils";
import { winnersHref, type WinnersFilter } from "@/lib/winners";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "winnersPage" });
  return buildPageMetadata({ locale, path: "/winners", title: t("title"), description: t("subtitle") });
}

function one(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

/** Spec 011 Part C: winners of all events, by year, activity and group. */
export default async function WinnersIndexPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const sp = await searchParams;
  const year = Number(one(sp.year));
  const filter: WinnersFilter = {
    year: Number.isInteger(year) && year > 2000 && year < 3000 ? year : null,
    activity: one(sp.activity).slice(0, 60),
    group: one(sp.group).slice(0, 60),
  };
  const t = await getTranslations("winnersPage");
  const data = await fetchPublicJson<WinnersPage>(`/api/v1/winners/${winnersHref(filter).slice("/winners".length)}`, 30);

  const chip = (href: string, active: boolean, label: string, key: string) => (
    <Link
      key={key}
      href={href}
      className={cn(
        "inline-flex min-h-12 items-center rounded-full px-4 text-sm font-semibold",
        active ? "bg-foreground text-background" : "border border-border bg-card text-foreground hover:border-primary",
      )}
    >
      {label}
    </Link>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-extrabold tracking-tight sm:text-3xl">{t("title")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <ShareButton title={t("title")} path={winnersHref(filter)} />
      </div>

      {data && data.years.length > 1 && (
        <nav aria-label={t("byYear")} className="flex flex-wrap gap-2">
          {chip(winnersHref({ ...filter, year: null }), !filter.year, t("allYears"), "y-all")}
          {data.years.map((y) => chip(winnersHref({ ...filter, year: y }), filter.year === y, String(y), `y-${y}`))}
        </nav>
      )}
      {data && data.activities.length > 1 && (
        <nav aria-label={t("byActivity")} className="flex flex-wrap gap-2">
          {chip(winnersHref({ ...filter, activity: "" }), !filter.activity, t("allActivities"), "a-all")}
          {data.activities.map((a) =>
            chip(
              winnersHref({ ...filter, activity: a.slug }),
              filter.activity === a.slug,
              `${a.icon ? `${a.icon} ` : ""}${pickField(locale, a, "name")}`,
              `a-${a.slug}`,
            ),
          )}
        </nav>
      )}
      {data && data.groups.length > 1 && (
        <nav aria-label={t("byGroup")} className="flex flex-wrap gap-2">
          {chip(winnersHref({ ...filter, group: "" }), !filter.group, t("allGroups"), "g-all")}
          {data.groups.map((g) =>
            chip(winnersHref({ ...filter, group: g.slug }), filter.group === g.slug, pickField(locale, g, "name"), `g-${g.slug}`),
          )}
        </nav>
      )}

      {!data || data.items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
          {filter.year || filter.activity || filter.group ? t("noneForFilter") : t("empty")}
        </div>
      ) : (
        <WinnersGrid winners={data.items} showEvent />
      )}
    </div>
  );
}
