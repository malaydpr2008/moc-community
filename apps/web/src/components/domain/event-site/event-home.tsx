"use client";

import * as React from "react";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { CategoryWinners, Coverage, FestivalDetail, FestivalSections, LiveFeed, NewsPost } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { CoverageHome } from "@/components/domain/coverage/coverage-home";
import { AppButton, HeroTools } from "@/components/domain/event-site/hero-tools";
import { MemberCard } from "@/components/domain/event-site/member-card";
import { NameSearch } from "@/components/domain/event-site/name-search";
import { NowCard } from "@/components/domain/event-site/now-card";
import { OrganizationLine } from "@/components/domain/event-site/organization-line";
import { PageDesk } from "@/components/domain/control/page-desk";
import { StaffBar, StaffMatchButton } from "@/components/domain/control/staff-bar";
import { LIVE_REFRESH_MS, RARELY_MS, useLiveFeed } from "@/components/domain/live/use-live-feed";
import { NoticeBand } from "@/components/domain/live/notices";
import { HomeNews } from "@/components/domain/news/home-news";
import { WriteNews } from "@/components/domain/news/write-news";
import { ChannelLine, WhatsAppBox } from "@/components/domain/site/whatsapp";
import { InviteBox } from "@/components/domain/site/invite";
import { Hero, HERO_BUTTON, PlainList, PlainRow, TextLink, TEXT_LINK } from "@/components/domain/site/plain-list";
import { useSite } from "@/components/domain/site-provider";
import { VolunteerBox } from "@/components/domain/volunteers/volunteer-box";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { fetchFestivalDetail } from "@/lib/events/api";
import { isFront, type CoverageChoice } from "@/lib/events/coverage-choice";
import { eventDay, formatDateRange } from "@/lib/events/dates";
import { bigDate, dayAndTime, gameKinds, homePlan, timeInWords, type HomePlan } from "@/lib/events/event-home";
import { hasPassed } from "@/lib/events/intake";
import { organizationOf } from "@/lib/events/organization";
import { localDb, type LocalFestivalRecord, type LocalModuleRecord } from "@/lib/offline/db";
import { pick, pickField } from "@/lib/pick";
import { winnerFirst } from "@/lib/score-view";
import { sitePlatformLine } from "@/lib/site/shared";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

interface EventData {
  festival: LocalFestivalRecord;
  modules: LocalModuleRecord[];
}

function fromDetail(detail: FestivalDetail): EventData {
  return {
    festival: detail as unknown as LocalFestivalRecord,
    modules: (detail.modules ?? []) as unknown as LocalModuleRecord[],
  };
}

/** The server's copy first, then a fresh one; without internet the copy kept on the phone. */
function useEventData(slug: string, initial: FestivalDetail | null) {
  const [data, setData] = React.useState<EventData | null>(() => (initial ? fromDetail(initial) : null));
  const [loading, setLoading] = React.useState(!initial);

  React.useEffect(() => {
    let active = true;
    let fresh = false;
    // The device copy and the server are asked at the same time: a device store that never answers
    // (some private modes) must not keep the page waiting (spec 019).
    async function fromDevice() {
      const festival = await localDb.festivals.where("slug").equals(slug).first();
      if (!active || fresh || !festival) return;
      const modules = await localDb.modules.where("festival_id").equals(festival.id).toArray();
      if (!active || fresh) return;
      modules.sort((a, b) => (a.display_order ?? 0) - (b.display_order ?? 0));
      setData((old) => old ?? { festival, modules });
      setLoading(false);
    }
    void fromDevice().catch(() => {});
    void fetchFestivalDetail(slug)
      .catch(() => null)
      .then((res) => {
        if (!active) return;
        if (res?.ok && res.data) {
          fresh = true;
          const next = fromDetail(res.data);
          setData(next);
          void localDb.festivals.put(next.festival).catch(() => {});
          if (next.modules.length) void localDb.modules.bulkPut(next.modules).catch(() => {});
        }
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  return { data, loading };
}

function GameRow({ slug, mod, closed, on }: { slug: string; mod: LocalModuleRecord; closed: boolean; on: boolean }) {
  const t = useTranslations("eventHome");
  const locale = useLocale();
  const count = mod.open_categories_count ?? mod.categories_count ?? 0;
  const only = mod.only_open_category;
  const groups =
    only && only.entry_type === "TEAM"
      ? t("teamEvent", { group: pickField(locale, only, "name") })
      : only
        ? pickField(locale, only, "name")
        : count > 0
          ? t("categories", { count })
          : "";
  return (
    <PlainRow href={`/events/${slug}/activities/${mod.slug}`} title={pickField(locale, mod, "name")}>
      {[on ? t("onNow") : "", groups, closed ? t("entriesClosed") : ""]
        .filter(Boolean)
        .join(" · ")}
    </PlainRow>
  );
}

/** Cultural programs and fun games are many and small: one line that opens to all of them. */
function GameGroup({ slug, title, modules, live }: { slug: string; title: string; modules: LocalModuleRecord[]; live: readonly string[] }) {
  const locale = useLocale();
  if (modules.length === 0) return null;
  return (
    <li>
      <details className="group">
        <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 py-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
          <span className="min-w-0 flex-1">
            <span className="block text-[17px] font-semibold leading-6">{title}</span>
            <span className="block break-words text-base text-muted-foreground group-open:hidden">
              {modules.map((m) => pickField(locale, m, "name")).join(", ")}
            </span>
          </span>
          <ChevronDown
            className="h-5 w-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
            aria-hidden="true"
          />
        </summary>
        <PlainList className="mb-2 border-l-4 border-accent pl-4">
          {modules.map((m) => (
            <GameRow key={m.id} slug={slug} mod={m} closed={hasPassed(m.entries_close_at)} on={live.includes(m.slug)} />
          ))}
        </PlainList>
      </details>
    </li>
  );
}

/** Until when digitization is open, or from when. */
function useEntryTime(festival: LocalFestivalRecord, plan: HomePlan): string {
  const t = useTranslations("eventHome");
  const locale = useLocale();
  const { entries_open_at: opens, entries_close_at: closes } = festival;
  if (plan.register === "open") return closes ? t("closes", { time: dayAndTime(locale, closes) }) : "";
  return plan.register === "notYet" && opens ? t("opens", { time: dayAndTime(locale, opens) }) : "";
}

function EventHero({
  festival,
  plan,
  liveCount,
  canAsk,
  shareText,
}: {
  festival: LocalFestivalRecord;
  plan: HomePlan;
  shareText: string;
  liveCount: number;
  /** At least one game has not begun, so that a late entry can still be sent. */
  canAsk: boolean;
}) {
  const t = useTranslations("eventHome");
  const locale = useLocale();
  const { site } = useSite();
  const mainLine = sitePlatformLine(site, locale);
  const base = `/events/${festival.slug}`;
  const title = pickField(locale, festival, "title");
  const venue = pickField(locale, festival, "venue");
  const date = bigDate(locale, festival.start_date, festival.end_date);

  const button = {
    register: { href: `${base}/digitize`, text: t("register") },
    now: { href: `${base}/monitor`, text: t("seeNow") },
    results: { href: `${base}/winners`, text: t("results") },
    participants: { href: `${base}/participants`, text: t("participants") },
  }[plan.action];

  const time = useEntryTime(festival, plan);
  const note = plan.phase === "after" ? t("finished") : time || (plan.register === "open" ? "" : t("registrationClosed"));

  const quiet = "inline-flex min-h-12 items-center font-semibold text-white underline underline-offset-4";
  const extra =
    plan.register === "open" && plan.action !== "register" ? (
      <Link href={`${base}/digitize`} className={quiet}>
        {t("register")}
      </Link>
    ) : plan.register === "late" && canAsk ? (
      <Link href={`${base}/digitize`} className={quiet}>
        {t("askLate")}
      </Link>
    ) : null;

  const during = plan.phase === "during";
  const today = new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  }).format(new Date(`${eventDay()}T00:00:00Z`));

  return (
    <Hero className="relative pb-5 pt-3 lg:py-12">
      <FlowerPattern />
      <div className="relative grid gap-3.5 lg:grid-cols-[minmax(0,1fr)_25rem] lg:items-center lg:gap-x-16 lg:gap-y-9">
        <div className="min-w-0 space-y-3 lg:space-y-7">
          <OrganizationLine event={festival} className="mb-2.5 lg:mb-7" />
          {during && (
            <p className="font-semibold lg:text-xl">
              {plan.of > 1 ? t("dayOf", { day: plan.day, of: plan.of, date: today }) : today}
              {venue && <span className="block">{venue}</span>}
            </p>
          )}
          <h1 className="font-heading text-[27px] font-extrabold leading-[1.15] tracking-tight text-balance lg:text-[52px]">
            {during && liveCount > 0 ? t("gamesOnNow", { count: liveCount }) : title}
          </h1>
          {!during &&
            (date ? (
              <div className="flex items-center gap-4 lg:gap-7">
                <span
                  className={cn(
                    "-my-1.5 whitespace-nowrap font-heading font-extrabold leading-[0.85] lg:-my-4 tracking-[-0.05em] tabular-nums",
                    date.days.length > 3 ? "text-[56px] lg:text-[104px]" : "text-[84px] lg:text-[148px]",
                  )}
                >
                  {date.days}
                </span>
                <span className="min-w-0 border-l-2 border-white/40 pl-4 text-[17px] leading-[22px] lg:pl-7 lg:text-[22px] lg:leading-8">
                  <span className="block font-bold">{date.month}</span>
                  <span className="block">{date.weekdays}</span>
                  {venue && <span className="block break-words font-bold">{venue}</span>}
                </span>
              </div>
            ) : (
              <p className="text-lg font-semibold">
                {t("dateSoon")}
                {venue && <span className="block">{venue}</span>}
              </p>
            ))}
          <div className="flex flex-col gap-x-5 gap-y-2 sm:flex-row sm:flex-wrap sm:items-center">
            <Link href={button.href} className={cn(HERO_BUTTON, "lg:min-h-15 lg:px-9 lg:text-xl")}>
              {button.text}
            </Link>
            {note && <p className="font-medium">{note}</p>}
            {extra}
          </div>
        </div>
        <MemberCard />
        <div className="flex flex-col gap-3 lg:col-span-2 lg:flex-row lg:items-center lg:justify-between">
          <HeroTools
            share={festival.is_published !== false ? { title, text: shareText, path: base } : null}
          />
          <div className="text-center sm:text-left">
            {mainLine && <p className="font-bold">{mainLine}</p>}
            <p className="font-medium">{t("purpose")}</p>
          </div>
        </div>
      </div>
    </Hero>
  );
}

/** When a site admin shows the coverage before the event, the way to take part still stands at the top. */
function EntryBox({ festival, plan }: { festival: LocalFestivalRecord; plan: HomePlan }) {
  const t = useTranslations("eventHome");
  const time = useEntryTime(festival, plan);
  const open = plan.register === "open";
  if (!open && !time) return null;
  return (
    <div className="space-y-2 px-4 pb-4 pt-1">
      {open && (
        <Link
          href={`/events/${festival.slug}/digitize`}
          className="flex min-h-13 items-center justify-center rounded-[10px] bg-primary px-6 text-center text-[17px] font-bold text-primary-foreground hover:bg-primary-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          {t("register")}
        </Link>
      )}
      {time && <p className="text-balance font-medium">{time}</p>}
    </div>
  );
}

/** A floor drawing of petals and dots, faint behind the card: the festive sign of the first block. */
function FlowerPattern() {
  const ring = (count: number, draw: (angle: number) => React.ReactNode) =>
    Array.from({ length: count }, (_, i) => draw((360 / count) * i));
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 -left-4 -right-4 overflow-hidden sm:-left-6 sm:-right-6 lg:[mask-image:linear-gradient(to_left,transparent,#000_10rem)]">
      <svg
        viewBox="-200 -200 400 400"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        className="absolute -right-28 -top-24 h-88 w-88 text-white/20 lg:-right-32 lg:top-1/2 lg:h-168 lg:w-168 lg:-translate-y-1/2"
        style={{ maskImage: "radial-gradient(circle, #000 45%, transparent 71%)" }}
      >
        {ring(8, (a) => (
          <path key={`a${a}`} d="M0 -28C26 -58 20 -86 0 -104C-20 -86 -26 -58 0 -28Z" transform={`rotate(${a})`} />
        ))}
        {ring(16, (a) => (
          <path key={`b${a}`} d="M0 -104C22 -122 18 -146 0 -162C-18 -146 -22 -122 0 -104Z" transform={`rotate(${a + 11.25})`} />
        ))}
        {ring(16, (a) => (
          <circle key={`c${a}`} cy="-168" r="4" fill="currentColor" stroke="none" transform={`rotate(${a})`} />
        ))}
        {ring(32, (a) => (
          <circle key={`d${a}`} cy="-186" r="2.4" fill="currentColor" stroke="none" transform={`rotate(${a})`} />
        ))}
        <circle r="20" />
        <circle r="104" />
      </svg>
    </div>
  );
}

const H2 = "font-heading text-[19px] font-bold leading-7 lg:text-2xl";

/**
 * The first page of an event, and of the site while the event is the current one (spec 038, story 1).
 * Before it: the date and "Register". During it: the coverage (spec 075). After it: the results. A site admin can
 * also show the coverage on other days, or hide it.
 */
export function EventHome({
  slug,
  initial = null,
  sections = null,
  winners = [],
  news = [],
  coverage = null,
  feed: firstFeed = null,
  choice,
  begin,
}: {
  slug: string;
  initial?: FestivalDetail | null;
  sections?: FestivalSections | null;
  winners?: CategoryWinners[];
  news?: NewsPost[];
  /** With the coverage: the first cards and scores, so that they are on the very first picture. */
  coverage?: Coverage | null;
  feed?: LiveFeed | null;
  /** When visitors see the coverage. It comes with the page, because the settings of the site can be older. */
  choice: CoverageChoice;
  /** When the server made this page. */
  begin: number;
}) {
  const t = useTranslations("eventHome");
  const tCoverage = useTranslations("coverage");
  const tEvents = useTranslations("events");
  const tNominate = useTranslations("talentNominations");
  const tShare = useTranslations("share");
  const tRally = useTranslations("rally");
  const locale = useLocale();
  const { site } = useSite();
  const { session } = useAuth();
  const { data, loading } = useEventData(slug, initial);
  const plan = data && homePlan(data.festival, sections);
  const covers = Boolean(plan && isFront(choice, plan.phase));
  const liveFeed = useLiveFeed(slug, !covers ? 20_000 : plan?.phase === "after" ? RARELY_MS : LIVE_REFRESH_MS, firstFeed);
  const { feed, refresh } = liveFeed;

  if (!data || !plan) {
    return loading ? (
      <LoadingBox className="h-72 rounded-xl bg-secondary" />
    ) : (
      <div className="space-y-3 py-8 text-center">
        <p className="text-lg">{tEvents("festivalNotFound")}</p>
        <TextLink href="/events">{tEvents("backToEvents")}</TextLink>
      </div>
    );
  }

  const { festival, modules } = data;
  const { sports, cultural, fun } = gameKinds(modules);
  const base = `/events/${festival.slug}`;
  const during = plan.phase === "during";
  const live = during ? (feed?.live ?? []) : [];
  const upNext = during ? (feed?.up_next ?? []).slice(0, 4) : [];
  const finished = during ? (feed?.just_finished ?? []).slice(0, 3) : [];
  const medals = during ? (feed?.highlights ?? []).slice(0, 3) : winners.slice(0, 6);
  const description = pickField(locale, festival, "description");
  const title = pickField(locale, festival, "title");
  const organization = organizationOf(festival, site);
  const venue = pickField(locale, festival, "venue");
  const shareText = [
    [formatDateRange(locale, festival.start_date, festival.end_date), venue].filter(Boolean).join(", "),
    plan.register === "open" ? tShare("inviteText") : "",
  ]
    .filter(Boolean)
    .join(locale === "hi" ? "। " : ". ");
  /** "Team A won by 2 sets to 0", or the words of the server for a game without sets. */
  const resultOf = (item: (typeof finished)[number]) => {
    const sets = winnerFirst(item.score_payload, item.winner_side);
    const side = sideName(item.winner_side === "B" ? item.side_b_name : item.side_a_name, locale);
    return sets ? `${tRally("wonSets", { side, a: sets.a, b: sets.b })} (${sets.points})` : item.score_summary;
  };
  const vs = (a: string, b: string) => [a, b].map((s) => sideName(s, locale)).filter(Boolean).join(" – ");

  const people = (
    <section className="space-y-3">
      <h2 className={H2}>{during ? t("whenIsMyTurn") : t("onTheList")}</h2>
      <NameSearch slug={festival.slug} />
      <TextLink href={`${base}/participants`}>
        {sections?.people_count ? t("allPeople", { count: sections.people_count }) : t("allPeopleNoCount")}
      </TextLink>
      {plan.phase !== "before" && cultural.length > 0 && (
        <TextLink href={`${base}/photos`} className="flex">
          {t("photos")}
        </TextLink>
      )}
    </section>
  );

  const after = plan.phase === "after";
  const canAsk = modules.some((m) => (m.live_status ?? "UPCOMING") === "UPCOMING");
  const newsBlock = <HomeNews key={festival.slug} slug={festival.slug} first={news} lead={after} live={during} />;

  const results = medals.length > 0 && (
    <section>
      <h2 className={H2}>{during ? t("latestResults") : t("results")}</h2>
      <PlainList>
        {medals.map((w) => (
          <PlainRow
            key={w.category_id}
            href={`/events/${w.festival_slug}/activities/${w.module_slug}`}
            title={`${pickField(locale, w, "module_name")}, ${pickField(locale, w, "category_name")}`}
          >
            {w.places
              .slice(0, 3)
              .map((p) => t("placeName", { rank: p.rank, name: p.name }))
              .join(", ")}
          </PlainRow>
        ))}
      </PlainList>
      {sections?.winners && <TextLink href={`${base}/winners`}>{t("allResults")}</TextLink>}
    </section>
  );

  const games = (
    <section>
      <h2 className={H2}>{t("games")}</h2>
      {modules.length === 0 ? (
        <p className="py-3 text-muted-foreground">{t("gamesSoon")}</p>
      ) : (
        <PlainList>
          {sports.map((m) => (
            <GameRow
              key={m.id}
              slug={festival.slug}
              mod={m}
              on={live.some((item) => item.module_slug === m.slug)}
              closed={plan.register === "open" && hasPassed(m.entries_close_at)}
            />
          ))}
          <GameGroup slug={festival.slug} title={t("cultural")} modules={cultural} live={live.map((x) => x.module_slug)} />
          <GameGroup slug={festival.slug} title={t("fun")} modules={fun} live={live.map((x) => x.module_slug)} />
        </PlainList>
      )}
    </section>
  );

  const boxes = (
    <>
      {festival.volunteers_open && <VolunteerBox slug={festival.slug} />}
      {festival.is_published !== false && <InviteBox title={title} text={shareText} path={base} />}
    </>
  );
  const nominations = festival.nominations_open && !hasPassed(festival.nominations_close_at) && (
    <TextLink href={`${base}/nominations`}>{tNominate("openLink")}</TextLink>
  );
  const about = (
    <div className="space-y-2 text-muted-foreground">
      {description && <p className="whitespace-pre-line break-words">{description}</p>}
      <p>{t("organizedBy", { name: pick(locale, organization.en, organization.hi) })}</p>
    </div>
  );

  if (covers) {
    return (
      <CoverageHome
        festival={festival}
        plan={plan}
        sections={sections}
        first={coverage}
        begin={begin}
        live={liveFeed}
        entry={plan.phase === "before" && <EntryBox festival={festival} plan={plan} />}
      >
        <div className="grid gap-8 border-t-8 border-secondary px-4 pt-6 lg:mt-10 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-16 lg:border-t lg:border-border lg:px-0 lg:pt-10">
          <div className="lg:hidden">{people}</div>
          <div className="min-w-0 space-y-8">
            {games}
            {boxes}
          </div>
          <aside className="space-y-5">
            <div className="hidden lg:block">{people}</div>
            <nav aria-label={t("more")} className="flex flex-col items-start">
              <h2 className={H2}>{t("more")}</h2>
              {session.authenticated && <TextLink href="/me#my-entries">{t("myEntries")}</TextLink>}
              {plan.register === "open" && <TextLink href={`${base}/digitize`}>{t("register")}</TextLink>}
              {plan.register === "late" && canAsk && <TextLink href={`${base}/digitize`}>{t("askLate")}</TextLink>}
              {during && sections?.schedule && <TextLink href={`${base}/monitor`}>{t("seeNow")}</TextLink>}
              {sections?.winners && <TextLink href={`${base}/winners`}>{t("allResults")}</TextLink>}
              {sections?.info && <TextLink href={`${base}/info`}>{t("info")}</TextLink>}
              {nominations}
              <TextLink href="/events">{t("allEvents")}</TextLink>
              <AppButton className={TEXT_LINK}>{tCoverage("app")}</AppButton>
            </nav>
            {about}
          </aside>
        </div>
      </CoverageHome>
    );
  }

  return (
    <div className="space-y-7 lg:space-y-10">
      <EventHero festival={festival} plan={plan} liveCount={live.length} canAsk={canAsk} shareText={shareText} />
      <StaffBar slug={festival.slug} festivalId={festival.id} />
      <WriteNews slug={festival.slug} festivalId={festival.id} journalists />
      <PageDesk slug={festival.slug} festivalId={festival.id} onChanged={() => void refresh()} />
      {(feed?.notices?.length ?? 0) > 0 && <NoticeBand notices={feed?.notices ?? []} />}
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-16">
        {/* On a phone the name search comes before the games; on a computer beside them. */}
        {!during && <div className="lg:hidden">{people}</div>}
        <div className="min-w-0 space-y-8">
          {plan.phase === "before" && <WhatsAppBox />}
          {live.length > 0 && (
            <section aria-label={t("onNow")} className="grid gap-3 sm:grid-cols-2">
              {live.map((item) => (
                <div key={`${item.kind}-${item.id}`} className="space-y-2">
                  <NowCard item={item} slug={festival.slug} />
                  {item.kind === "match" && (
                    <StaffMatchButton slug={festival.slug} festivalId={festival.id} matchId={item.id} status={item.status ?? ""} />
                  )}
                </div>
              ))}
            </section>
          )}
          {during && <ChannelLine text="live" />}
          {upNext.length > 0 && (
            <section>
              <h2 className={H2}>{t("next")}</h2>
              <PlainList>
                {upNext.map((item) => (
                  <PlainRow
                    key={`${item.kind}-${item.id}`}
                    href={`${base}/activities/${item.module_slug}`}
                    title={`${pickField(locale, item, "module_name")}, ${pickField(locale, item, "category_name")}`}
                  >
                    {[
                      item.kind === "performance" ? item.performer_name : vs(item.side_a_name, item.side_b_name),
                      item.scheduled_at ? timeInWords(locale, item.scheduled_at) : "",
                      item.place,
                    ]
                      .filter(Boolean)
                      .join(", ")}
                  </PlainRow>
                ))}
              </PlainList>
            </section>
          )}
          {during && <div className="lg:hidden">{people}</div>}
          {during && newsBlock}
          {finished.length > 0 && (
            <section>
              <h2 className={H2}>{t("justFinished")}</h2>
              <PlainList>
                {finished.map((item) => (
                  <PlainRow
                    key={`${item.kind}-${item.id}`}
                    href={
                      item.kind === "match" ? `${base}/matches/${item.id}` : `${base}/activities/${item.module_slug}`
                    }
                    title={
                      item.kind === "performance" ? item.performer_name : vs(item.side_a_name, item.side_b_name)
                    }
                  >
                    {[pickField(locale, item, "module_name"), resultOf(item)].filter(Boolean).join(", ")}
                  </PlainRow>
                ))}
              </PlainList>
            </section>
          )}
          {after && newsBlock}
          {results}
          {after && <WhatsAppBox />}
          {plan.phase === "before" && newsBlock}
          {games}
          {boxes}
        </div>
        <aside className="space-y-5">
          <div className="hidden lg:block">{people}</div>
          <nav aria-label={t("more")} className="flex flex-col items-start border-t border-border pt-2">
            {session.authenticated && <TextLink href="/me#my-entries">{t("myEntries")}</TextLink>}
            {sections?.info && <TextLink href={`${base}/info`}>{t("info")}</TextLink>}
            {nominations}
            <TextLink href="/events">{t("allEvents")}</TextLink>
          </nav>
          {about}
        </aside>
      </div>
    </div>
  );
}
