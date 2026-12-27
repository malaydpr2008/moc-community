"use client";

import type { CoverageLink } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Cards, type ListEvent } from "@/components/domain/coverage/card-list";
import { useListEvent } from "@/components/domain/coverage/event-day";
import { EventGoesOn, useBelow } from "@/components/domain/coverage/event-goes-on";
import { hiddenPhotos, hidePhoto } from "@/components/domain/coverage/use-coverage";
import { NotHere, useFresh } from "@/components/domain/fresh";
import { WriteNews } from "@/components/domain/news/write-news";
import { leaveOut } from "@/lib/events/coverage";
import { fetchLink, type LinkKind } from "@/lib/events/coverage-api";
import type { BelowAnswer } from "@/lib/events/event-below";
import { cardTitle } from "@/lib/events/link-words";

/** A photo that was taken down leaves the screen within a minute. */
const AGAIN_MS = 60_000;

/** One photo of a participant, or the winners of one group, as it opens from a message: the card of the front page. */
export function SharedCard({
  slug,
  kind,
  id,
  first,
  below: answer,
}: {
  slug: string;
  kind: LinkKind;
  id: string;
  first: CoverageLink | null;
  below: BelowAnswer;
}) {
  const t = useTranslations("coverage");
  const say = useTranslations();
  const locale = useLocale();
  const ask = React.useCallback(() => fetchLink(slug, kind, id), [slug, kind, id]);
  const { data, state, load } = useFresh(ask, first, AGAIN_MS);
  const [hidden, setHidden] = React.useState<ReadonlySet<string>>(new Set());
  const below = useBelow(slug, answer);
  const event: ListEvent = useListEvent(below) ?? { id: "", slug, title: "", venue: "", day: "", published: true, schedule: false, begun: true, over: true };

  const ids = data ? [data.card.key, ...data.card.photos.map((p) => p.id)].join(" ") : id;
  const top = React.useMemo(() => new Set(ids.split(" ")), [ids]);
  const [card] = data && state === "here" ? leaveOut([data.card], hidden) : [];
  const hide = (photo: string) => {
    hidePhoto(photo);
    setHidden(hiddenPhotos());
    // To the words that it is gone, or to the photos that are left.
    window.scrollTo(0, 0);
  };

  return (
    <EventGoesOn slug={slug} below={below} page={`${kind}-${id}`} top={top} flush={Boolean(card)}>
      {data && card ? (
        // The grey band stands between cards, and nothing is above this one.
        <div className="[&>div]:border-t-0 lg:[&>div]:border-t">
          <h1 className="sr-only">{cardTitle(card, locale, say)}</h1>
          <Cards linked eager cards={[card]} event={event} now={Date.parse(data.generated_at)} hide={hide} />
          {kind === "winners" && (
            <div className="px-4 pb-4 empty:hidden lg:px-0 lg:pt-4">
              <WriteNews slug={slug} festivalId={event.id} about={{ group: id }} />
            </div>
          )}
        </div>
      ) : (
        <NotHere state={state} gone={t(kind === "photos" ? "photoGone" : "winnersGone")} again={() => void load()} />
      )}
    </EventGoesOn>
  );
}
