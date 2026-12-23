import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { CategoryWinners, FestivalDetail, HomePayload, NewsPage } from "@moc-community/api-client";

import { EventHome } from "@/components/domain/event-site/event-home";
import { InstallPwaBanner } from "@/components/domain/install-pwa-banner";
import { EventMeta, EventRow, EventStateBadge, SectionTitle, WinnersGrid } from "@/components/domain/site/event-bits";
import { HomeNews } from "@/components/domain/news/home-news";
import { AdminStartHint, MemberQuickButtons } from "@/components/domain/site/home-client-bits";
import { ChannelBox } from "@/components/domain/site/channel";
import { SiteInvite } from "@/components/domain/site/invite";
import { Hero, HERO_BUTTON, PlainList, TextLink } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { newsListPath } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { buildPageMetadata, getBrand } from "@/lib/seo/metadata";
import { fetchPublicJson, getSite } from "@/lib/site/server";
import { siteAbout, siteName, siteTagline } from "@/lib/site/shared";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const brand = await getBrand(locale);
  return buildPageMetadata({ locale, path: "/", title: brand.siteName, isHome: true });
}

/** The current event takes the whole first page; without one, the community and its events (spec 038). */
export default async function HomePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("site.home");
  const [site, home] = await Promise.all([getSite(), fetchPublicJson<HomePayload>("/api/v1/home/", 30)]);

  const current = home?.current.festival ?? null;
  if (current?.slug) {
    const path = `/api/v1/festivals/${encodeURIComponent(current.slug)}`;
    const sections = home?.current.sections ?? null;
    const [detail, winners, news] = await Promise.all([
      fetchPublicJson<FestivalDetail>(`${path}/`, 30),
      sections?.winners ? fetchPublicJson<CategoryWinners[]>(`${path}/winners/`, 30) : null,
      sections?.news ? fetchPublicJson<NewsPage>(newsListPath(current.slug), 15) : null,
    ]);
    return (
      <div className="space-y-8">
        <EventHome slug={current.slug} initial={detail} sections={sections} winners={winners ?? []} news={news?.posts} />
        <AdminStartHint hasEvents />
      </div>
    );
  }

  const upcoming = home?.upcoming ?? [];
  const finished = home?.finished ?? [];
  const winners = home?.latest_winners ?? [];
  const next = upcoming[0];
  const aboutLine = siteTagline(site, locale) || siteAbout(site, locale);

  return (
    <div className="space-y-8 lg:space-y-10">
      <Hero>
        <div className="space-y-4">
          <h1 className="font-heading text-[28px] font-extrabold leading-tight tracking-tight text-balance lg:text-[44px]">
            {siteName(site, locale)}
          </h1>
          {aboutLine && <p className="line-clamp-3 max-w-2xl text-lg">{aboutLine}</p>}
          <Link href="/events" className={HERO_BUTTON}>
            {t("allEvents")}
          </Link>
        </div>
      </Hero>

      <AdminStartHint hasEvents={Boolean(upcoming.length || finished.length)} />
      <nav aria-label={t("quickButtons")} className="flex flex-wrap gap-2 empty:hidden">
        <MemberQuickButtons />
      </nav>

      {next && (
        <section className="space-y-2">
          <SectionTitle>{t("nextEvent")}</SectionTitle>
          <EventStateBadge festival={next} />
          <h2 className="font-heading text-2xl font-extrabold leading-tight">
            <Link href={`/events/${next.slug}`} className="hover:text-primary">
              {pickField(locale, next, "title")}
            </Link>
          </h2>
          <EventMeta festival={next} className="text-base text-muted-foreground" />
          <TextLink href={`/events/${next.slug}`}>{t("openEvent")}</TextLink>
        </section>
      )}

      <HomeNews first={home?.latest_news ?? []} />

      {winners.length > 0 && (
        <section>
          <SectionTitle>{t("latestWinners")}</SectionTitle>
          <WinnersGrid winners={winners} showEvent />
        </section>
      )}

      {finished.length > 0 && (
        <section>
          <SectionTitle action={<TextLink href="/events">{t("allEvents")}</TextLink>}>{t("past")}</SectionTitle>
          <PlainList className="max-w-3xl">
            {finished.map((f) => (
              <EventRow key={f.id} festival={f} />
            ))}
          </PlainList>
        </section>
      )}

      <ChannelBox />
      <SiteInvite />
      <InstallPwaBanner />
    </div>
  );
}
