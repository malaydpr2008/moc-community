import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { FestivalDetail, HomePayload } from "@moc-community/api-client";

import { EventHome } from "@/components/domain/event-site/event-home";
import { InstallPwaBanner } from "@/components/domain/install-pwa-banner";
import { EventMeta, EventRow, EventStateBadge, SectionTitle, WinnersGrid } from "@/components/domain/site/event-bits";
import { HomeNews } from "@/components/domain/news/home-news";
import { AdminStartHint, AskAgain, MemberQuickButtons } from "@/components/domain/site/home-client-bits";
import { WhatsAppBox } from "@/components/domain/site/whatsapp";
import { SiteInvite } from "@/components/domain/site/invite";
import { Hero, HERO_BUTTON, PlainList, TextLink } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { buildPageMetadata, getBrand } from "@/lib/seo/metadata";
import { eventFirst } from "@/lib/site/event-first";
import { fetchPublicJson, getSite } from "@/lib/site/server";
import { sharedLive } from "@/lib/site/share-card";
import { siteAbout, siteName, siteTagline } from "@/lib/site/shared";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const [brand, home] = await Promise.all([getBrand(locale), fetchPublicJson<HomePayload>("/api/v1/home/", 30)]);
  const slug = home?.current.festival?.slug;
  // While something is on, the link to the site says what; at other times it shows the picture of the site.
  return buildPageMetadata({ locale, path: "/", title: brand.siteName, description: brand.defaultDescription, isHome: true, shared: slug ? await sharedLive(locale, slug) : null });
}

/** The current event takes the whole first page; without one, the community and its events (spec 038). */
export default async function HomePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("site.home");
  const [site, home] = await Promise.all([getSite(), fetchPublicJson<HomePayload>("/api/v1/home/", 30)]);

  // Without an answer nobody knows whether there is an event, and a first page without it would be wrong.
  if (!home) return <AskAgain />;

  const current = home.current.festival;
  if (current?.slug) {
    const detail = await fetchPublicJson<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(current.slug)}/`, 30);
    return (
      <div className="space-y-8">
        <EventHome slug={current.slug} {...await eventFirst(current.slug, detail, home.current.sections ?? null)} />
        <AdminStartHint hasEvents />
      </div>
    );
  }

  const { upcoming, finished, latest_winners: winners } = home;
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

      <HomeNews first={home.latest_news} />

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

      <WhatsAppBox />
      <SiteInvite />
      <InstallPwaBanner />
    </div>
  );
}
