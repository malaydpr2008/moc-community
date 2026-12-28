"use client";

import type { LiveFeed, LiveItem } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Board, useBoard } from "@/components/domain/coverage/board";
import { LIVE_REFRESH_MS, RARELY_MS, useLiveFeed } from "@/components/domain/live/use-live-feed";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { ofGame } from "@/lib/events/board";
import { timeInWords } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";

/** What comes next in this game today: when, where, and who plays. */
function Next({ item, slug }: { item: LiveItem; slug: string }) {
  const t = useTranslations("monitor");
  const locale = useLocale();
  const names = [pickField(locale, item, "side_a_name"), pickField(locale, item, "side_b_name")].map((n) => sideName(n, locale)).filter(Boolean);
  return (
    <Link href={`/events/${slug}/matches/${item.id}`} className="flex min-h-12 flex-wrap items-center gap-x-2 border-t border-border px-4 py-2 first:border-0 hover:bg-secondary">
      <span className="text-muted-foreground">{t("next")}</span>
      <strong className="tabular-nums">{timeInWords(locale, item.scheduled_at ?? "")}</strong>
      {item.place && <span className="text-muted-foreground">{item.place}</span>}
      <span className="min-w-0 break-words font-semibold">{names.join(" – ") || pickField(locale, item, "category_name")}</span>
    </Link>
  );
}

/**
 * Spec 081: what of this game is on now, with its score, at the top of its page. Whoever scans the code at a court came
 * for this.
 */
export function GameNow({ slug, moduleSlug, festivalId }: { slug: string; moduleSlug: string; festivalId: string }) {
  const t = useTranslations("eventHome");
  // Before and after the event nothing is on.
  const [every, setEvery] = React.useState(LIVE_REFRESH_MS);
  const { feed } = useLiveFeed(slug, every);
  React.useEffect(() => {
    if (feed) setEvery(feed.phase === "during" ? LIVE_REFRESH_MS : RARELY_MS);
  }, [feed]);
  const here = React.useMemo<LiveFeed | null>(() => feed && ofGame(feed, moduleSlug), [feed, moduleSlug]);
  const { slots, on, mine } = useBoard(slug, here, 0, `game-${moduleSlug}`);
  const next = here?.up_next?.[0];
  if (!slots.length && !next) return null;
  return (
    <section aria-label={t("onNow")} className="overflow-hidden rounded-xl border-2 border-primary bg-card [&_li:first-child]:border-0">
      {on > 0 && (
        <h2 className="flex items-center gap-2 px-4 pt-2.5 font-heading text-[20px] font-extrabold leading-6">
          <span aria-hidden="true" className="h-[11px] w-[11px] shrink-0 rounded-full bg-primary" />
          {t("onNow")}
        </h2>
      )}
      <Board inGame slots={slots} mine={mine} slug={slug} festivalId={festivalId} />
      {next && <Next item={next} slug={slug} />}
    </section>
  );
}
