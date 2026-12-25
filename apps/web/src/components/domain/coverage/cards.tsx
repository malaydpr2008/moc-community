"use client";

import type { CoverageCard, CoveragePhoto, CoverageResult, EventNotice, LiveItem, NewsPost } from "@moc-community/api-client";
import { Megaphone, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Shot } from "@/components/domain/coverage/shot";
import { STEADY } from "@/components/domain/coverage/use-place";
import { Words } from "@/components/domain/coverage/words";
import { PROBLEM } from "@/components/domain/news/bits";
import { CARD_TITLE } from "@/components/domain/site/plain-list";
import { useShare, type ShareContent } from "@/components/domain/use-share";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { dayInWords } from "@/lib/event-desk";
import { agoOf, frame, namesOf, seesPhoto, shortTime, type Soon } from "@/lib/events/coverage";
import { entryPhotoPath } from "@/lib/events/entry-photos-api";
import { timeInWords } from "@/lib/events/event-home";
import { headline } from "@/lib/events/news";
import { newsPhotoPath } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** What every card of the list needs to know about the page around it. */
export interface Around {
  slug: string;
  /** The event, as people call it. */
  title: string;
  now: number;
  signedIn: boolean;
  /** False for a test event: its link opens for nobody. */
  shares: boolean;
  /** Opens a photo over the page. */
  openPhoto: (id: string) => void;
  /** A photo that could not be reported, and why. */
  problem: { id: string; words: string } | null;
  /** The words and the work of the button on the right under photos of participants. */
  photoButton: string;
  onPhotoButton: (photos: CoveragePhoto[]) => void;
}

const RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
export const OUTLINED = cn(
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-input bg-background px-4 py-2 text-center font-bold hover:border-primary",
  RING,
);
const TEXT_BUTTON = cn("inline-flex min-h-12 items-center gap-2 rounded-lg px-2.5 hover:bg-secondary", RING);
const RESULTS = 5;
const HOUR = 3_600_000;

/** One card: a grey band above it on a phone, a frame on a computer. */
export function Box({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div {...STEADY} className="border-t-8 border-secondary lg:mb-5 lg:overflow-hidden lg:rounded-xl lg:border lg:border-border">
      <div className={cn("flow-root", className)}>{children}</div>
    </div>
  );
}

function useWhen(now: number) {
  const t = useTranslations("coverage.ago");
  const locale = useLocale();
  return (iso: string) => {
    const ago = agoOf(iso, now);
    if (ago.unit === "clock") return timeInWords(locale, iso);
    return ago.unit === "now" ? t("now") : t(ago.unit, { n: ago.n });
  };
}

function Label({ what, when, strong = false }: { what: string; when: string; strong?: boolean }) {
  return (
    <p className="break-words leading-[22px]">
      <strong className={strong ? "text-accent-foreground" : "text-primary"}>{what}</strong>{" "}
      <span className="text-muted-foreground">{when}</span>
    </p>
  );
}

function Actions({ share, children }: { share: ShareContent | null; children?: React.ReactNode }) {
  const t = useTranslations("share");
  const { copied, shareNow } = useShare(share ?? { title: "" });
  if (!share && !children) return <div className="h-3" />;
  return (
    <div className="flex items-center justify-between px-1.5 pb-1">
      {share ? (
        <button type="button" onClick={() => void shareNow()} aria-label={`${t("button")}: ${share.title}`} className={cn(TEXT_BUTTON, "font-semibold")}>
          <Share2 className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span role="status">{t(copied ? "copied" : "button")}</span>
        </button>
      ) : (
        <span />
      )}
      {children}
    </div>
  );
}

function PhotosCard({ card, first, around }: { card: CoverageCard; first: boolean; around: Around }) {
  const t = useTranslations("coverage");
  const tPhotos = useTranslations("photos");
  const locale = useLocale();
  const when = useWhen(around.now);
  const { photos } = card;
  const name = (photo: CoveragePhoto) => pickField(locale, photo, "name");
  const { names, more } = namesOf(photos, name);
  const [a = "", b = ""] = names;
  const title = more ? t("many", { a, b, count: more }) : b ? t("two", { a, b }) : a;
  const programme = [pickField(locale, card, "game"), pickField(locale, card, "group")].filter(Boolean).join(", ");
  const hidden = photos.length - 4;
  const shot = (photo: CoveragePhoto, ratio: number, size: "large" | "half" | "small", count = 0) => (
    <Shot
      key={photo.id}
      src={entryPhotoPath(photo.id, true)}
      alt={tPhotos("altOne", { name: name(photo) })}
      label={count ? t("morePhotos", { count }) : undefined}
      ratio={ratio}
      eager={first && size !== "small"}
      small={size === "small"}
      onOpen={() => around.openPhoto(photo.id)}
      className={size === "large" ? "lg:max-h-[70vh]" : undefined}
    >
      {count > 0 && (
        <span aria-hidden="true" className="absolute inset-0 flex items-center justify-center bg-stone-900/55 font-heading text-[26px] font-extrabold text-white">
          +{count}
        </span>
      )}
    </Shot>
  );
  const few = photos.slice(1, 4);
  return (
    <Box>
      {photos.length === 2 ? (
        <div className="grid grid-cols-2 gap-1">{photos.map((p) => shot(p, 0.8, "half"))}</div>
      ) : (
        <>
          {shot(photos[0], frame(photos[0].ratio, photos.length > 1 ? 1 : 0.8), "large")}
          {few.length > 0 && (
            <div className={cn("mt-1 grid gap-1", few.length === 2 ? "grid-cols-2" : "grid-cols-3")}>
              {few.map((p, i) => shot(p, few.length === 2 ? 1.5 : 1, "small", i === 2 && hidden > 0 ? hidden : 0))}
            </div>
          )}
        </>
      )}
      <div className="px-4 pb-0.5 pt-3">
        <Label what={programme} when={when(card.at)} />
        <p className="break-words text-[18px] font-bold leading-[25px]">{title}</p>
        {around.problem && photos.some((p) => p.id === around.problem?.id) && (
          <p role="alert" className={cn(PROBLEM, "mt-2")}>
            {around.problem.words}
          </p>
        )}
      </div>
      <Actions
        share={
          around.shares
            ? {
                title: `${programme}: ${title}`,
                text: around.title,
                path: photos.length === 1 && photos[0].number ? `/events/${around.slug}/people/${photos[0].number}` : `/events/${around.slug}`,
              }
            : null
        }
      >
        <button type="button" onClick={() => around.onPhotoButton(photos)} className={cn(TEXT_BUTTON, "font-medium text-muted-foreground")}>
          {around.photoButton}
        </button>
      </Actions>
    </Box>
  );
}

function NewsCard({ card, post, first, around }: { card: CoverageCard; post: NewsPost; first: boolean; around: Around }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const when = useWhen(around.now);
  const { title, small } = headline(post, locale);
  const href = `/events/${post.event_slug}/news/${post.id}`;
  return (
    <Box>
      {seesPhoto(post, around.signedIn) && (
        <Shot href={href} src={newsPhotoPath(post.id, true)} alt={t("photoAlt")} ratio={frame(post.photo_ratio)} eager={first} className="lg:max-h-[70vh]" />
      )}
      <div className="px-4 pb-0.5 pt-3">
        <Label what={pickField(locale, post, "game") || t(`kind.${post.kind}`)} when={when(card.at)} />
        {small && <p className="break-words">{small}</p>}
        <h2 className={cn(CARD_TITLE, "mt-0.5")}>
          <Link href={href} className={cn("rounded-md hover:text-primary", RING)}>
            {title}
          </Link>
        </h2>
        {post.body.trim() && <Words text={post.body.trim()} className="mt-1" />}
      </div>
      <Actions share={around.shares ? { title, text: around.title, path: href } : null} />
    </Box>
  );
}

function ResultRow({ result, slug }: { result: CoverageResult; slug: string }) {
  const t = useTranslations("coverage");
  const locale = useLocale();
  const winner = sideName(pickField(locale, result, "winner"), locale);
  const loser = sideName(pickField(locale, result, "loser"), locale);
  const game = pickField(locale, result, "game");
  const drawn = result.outcome === "DRAW";
  return (
    <li className="border-t border-border">
      <Link href={`/events/${slug}/matches/${result.id}`} className={cn("group block break-words py-[9px]", RING)}>
        <strong className="block text-[18px] leading-[25px] group-hover:text-primary">
          {drawn ? t("level", { a: winner, b: loser }) : t("won", { name: winner })}
        </strong>
        <span className="block text-muted-foreground">{drawn || !loser ? game : t("against", { game, name: loser })}</span>
        {result.score && <span className="block font-semibold tabular-nums">{result.score}</span>}
        {(result.words || result.outcome === "WALKOVER") && <span className="block">{result.words || t("stopped")}</span>}
      </Link>
    </li>
  );
}

function ResultsCard({ card, around }: { card: CoverageCard; around: Around }) {
  const t = useTranslations("coverage");
  const [all, setAll] = React.useState(false);
  const { results } = card;
  const more = results.length - RESULTS;
  // "Just finished" an hour later would be wrong.
  const fresh = around.now - Date.parse(results[0]?.at ?? card.at) < HOUR;
  return (
    <Box className="px-4 pb-3 pt-3.5">
      <h2 className={cn(CARD_TITLE, "mb-1")}>{t(fresh ? "justFinished" : "results")}</h2>
      <ul>
        {(all ? results : results.slice(0, RESULTS)).map((r) => (
          <ResultRow key={r.id} result={r} slug={around.slug} />
        ))}
      </ul>
      {!all && more > 0 && (
        <button type="button" onClick={() => setAll(true)} className={cn(OUTLINED, "mt-1 w-full")}>
          {t("showMore", { count: more })}
        </button>
      )}
    </Box>
  );
}

function WinnersCard({ card, around }: { card: CoverageCard; around: Around }) {
  const t = useTranslations("coverage");
  const locale = useLocale();
  const when = useWhen(around.now);
  const places = card.winners?.places ?? [];
  const final = card.winners?.final;
  const title = [pickField(locale, card, "game"), pickField(locale, card, "group")].filter(Boolean).join(", ");
  return (
    <Box className="bg-accent">
      <div className="px-4 pt-3.5">
        <Label strong what={t("winners")} when={when(card.at)} />
        <h2 className={cn(CARD_TITLE, "mb-1.5 mt-0.5")}>{title}</h2>
        <ol>
          {places.map((place) => {
            const first = place.rank === 1;
            const village = pickField(locale, place, "village");
            return (
              <li key={`${place.rank}-${place.registration_id}`} className="flex min-h-11 items-center gap-3 py-1">
                <span
                  className={cn(
                    "flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 border-primary font-heading font-extrabold",
                    first ? "bg-primary text-primary-foreground" : "bg-background text-primary",
                  )}
                >
                  {place.rank}
                </span>
                <span className="min-w-0 flex-1 break-words">
                  <span className={cn("block leading-6", first ? "text-[20px] font-bold" : "text-[17px] font-medium")}>{pickField(locale, place, "name")}</span>
                  {place.note && <span className="block text-muted-foreground">{place.note}</span>}
                </span>
                {village && <span className="max-w-[40%] break-words text-right text-muted-foreground">{village}</span>}
              </li>
            );
          })}
        </ol>
        {final?.score && <p className="pt-1 font-semibold tabular-nums">{t("final", { score: final.score })}</p>}
      </div>
      <Actions
        share={around.shares ? { title: `${t("winners")}: ${title}`, text: around.title, path: `/events/${around.slug}/winners` } : null}
      />
    </Box>
  );
}

function NoticeCard({ notice, around }: { notice: EventNotice; around: Around }) {
  const locale = useLocale();
  const when = useWhen(around.now);
  const title = pickField(locale, notice, "title");
  return (
    <Box className="bg-[#fef3c7] p-4 text-[#78350f] dark:bg-amber-950/60 dark:text-amber-100">
      <div className="flex items-start gap-3">
        <Megaphone className="mt-px h-6 w-6 shrink-0" aria-hidden="true" />
        <div className="min-w-0 flex-1 text-[17px] leading-6">
          {title && <p className="break-words font-heading text-[18px] font-extrabold">{title}</p>}
          <Words text={pickField(locale, notice, "text")} className={title ? undefined : "font-bold"} />
          <p className="text-base">{when(notice.created_at)}</p>
        </div>
      </div>
    </Box>
  );
}

/** One card of the coverage. `first`: it may be on the first screen, so its photo is asked for at once. */
export function Card({ card, first, around }: { card: CoverageCard; first: boolean; around: Around }) {
  if (card.kind === "PHOTOS") return card.photos.length ? <PhotosCard card={card} first={first} around={around} /> : null;
  if (card.kind === "NEWS") return card.news && <NewsCard card={card} post={card.news} first={first} around={around} />;
  if (card.kind === "RESULTS") return <ResultsCard card={card} around={around} />;
  if (card.kind === "WINNERS") return <WinnersCard card={card} around={around} />;
  return card.notice && <NoticeCard notice={card.notice} around={around} />;
}

export function SoonCard({ soon, slug, schedule }: { soon: Soon; slug: string; schedule: boolean }) {
  const t = useTranslations("coverage");
  const locale = useLocale();
  const who = (item: LiveItem) =>
    item.kind === "match"
      ? [pickField(locale, item, "side_a_name"), pickField(locale, item, "side_b_name")].map((n) => sideName(n, locale)).filter(Boolean).join(" – ")
      : pickField(locale, item, "performer_name");
  return (
    <Box className="px-4 pb-2.5 pt-3.5">
      <h2 className={cn(CARD_TITLE, "mb-1")}>{soon.when === "day" ? t("nextOn", { day: dayInWords(locale, soon.day) }) : t(soon.when)}</h2>
      <ul>
        {soon.items.map((item) => (
          <li key={item.id} className="border-t border-border">
            <Link
              href={item.kind === "match" ? `/events/${slug}/matches/${item.id}` : `/events/${slug}/activities/${item.module_slug}`}
              className={cn("flex min-h-12 gap-3.5 py-[9px] hover:text-primary", RING)}
            >
              {item.scheduled_at && <span className="min-w-15 font-heading text-[20px] font-extrabold leading-6 tabular-nums">{shortTime(item.scheduled_at)}</span>}
              <span className="min-w-0 flex-1 break-words">
                <span className="block leading-5">
                  <strong>{pickField(locale, item, "module_name")}</strong>{" "}
                  <span className="text-muted-foreground">{item.place || pickField(locale, item, "category_name")}</span>
                </span>
                <span className="block font-medium leading-[23px]">{who(item)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {schedule && (
        <Link href={`/events/${slug}/schedule`} className={cn(OUTLINED, "mt-1 w-full")}>
          {t("schedule")}
        </Link>
      )}
    </Box>
  );
}
