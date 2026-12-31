"use client";

import type { GalleryPhoto, PhotoChoice } from "@moc-community/api-client";
import { Images } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { PhotoWall } from "@/components/domain/photos/photo-wall";
import { NOTHING_BOX, PAGE_TITLE, SECTION_TITLE, PlainList, PlainRow, TextLink } from "@/components/domain/site/plain-list";
import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { findChoices, programmesOf } from "@/lib/events/entry-photos";
import { fetchGallery, fetchPhotoChoices } from "@/lib/events/entry-photos-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FEW = 60;

/**
 * Behind the one QR code of the event: the photos themselves, and every participant, to see all of theirs or to take
 * some. The search finds both.
 */
export function ChooseParticipant({
  slug,
  eventId,
  shares,
  first = "",
}: {
  slug: string;
  eventId: string;
  shares: boolean;
  /** The programme to begin with, when somebody comes from its page. */
  first?: string;
}) {
  const t = useTranslations("photos");
  const locale = useLocale();
  const [all, setAll] = React.useState<PhotoChoice[] | null>(null);
  const [photos, setPhotos] = React.useState<GalleryPhoto[]>([]);
  const [failed, setFailed] = React.useState(false);
  const [text, setText] = React.useState("");
  const [chosen, setProgramme] = React.useState(first);
  const [more, setMore] = React.useState(1);

  const load = React.useCallback(async () => {
    const [res, wall] = await Promise.all([orOffline(fetchPhotoChoices(slug)), orOffline(fetchGallery(slug))]);
    if (res.ok && res.data) setAll(res.data);
    if (wall.ok && wall.data) setPhotos(wall.data);
    setFailed(!res.ok || !wall.ok);
  }, [slug]);
  React.useEffect(() => void load(), [load]);

  const programmeName = (c: PhotoChoice) =>
    [pickField(locale, c, "game"), pickField(locale, c, "group")].filter(Boolean).join(", ");
  const programmes = programmesOf(all ?? []);
  // An old link may name a programme that is not there any more: then everybody is shown.
  const programme = programmes.some((p) => p.game_id === chosen) ? chosen : "";
  const found = findChoices(all ?? [], text, programme);
  const pictures = findChoices(photos, text, programme);

  return (
    <div className="max-w-2xl space-y-5">
      <header className="space-y-1">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p>{t("chooseHint")}</p>
      </header>
      {failed && (
        <div role="alert" className={cn(PROBLEM, "space-y-2")}>
          <p>{t("loadError")}</p>
          <button type="button" onClick={() => void load()} className={cn(BUTTON, LINE)}>
            {t("tryAgain")}
          </button>
        </div>
      )}
      {!all && !failed && <LoadingBox className="h-80 rounded-xl bg-secondary" />}
      {all && !all.length && <p className={NOTHING_BOX}>{t("nobodyYet")}</p>}
      {all && all.length > 0 && (
        <>
          <label className="block space-y-1.5">
            <span className="font-semibold">{t("search")}</span>
            <input
              type="search"
              value={text}
              onChange={(e) => {
                setText(e.target.value);
                setMore(1);
              }}
              className={cn(INPUT, "min-h-13")}
            />
          </label>
          {programmes.length > 1 && (
            <label className="block space-y-1.5">
              <span className="font-semibold">{t("programme")}</span>
              <select
                value={programme}
                onChange={(e) => {
                  setProgramme(e.target.value);
                  setMore(1);
                }}
                className={cn(INPUT, "min-h-13")}
              >
                <option value="">{t("allProgrammes")}</option>
                {programmes.map((p) => (
                  <option key={p.game_id} value={p.game_id}>
                    {pickField(locale, p, "game")}
                  </option>
                ))}
              </select>
            </label>
          )}
          {pictures.length > 0 && (
            <PhotoWall
              slug={slug}
              eventId={eventId}
              shares={shares}
              photos={pictures}
              onHide={(id) => setPhotos((rows) => rows.filter((p) => p.id !== id))}
            />
          )}
          {pictures.length > 0 && <h2 className={cn(SECTION_TITLE, "pt-3")}>{t("participants")}</h2>}
          {found.length ? (
            <PlainList>
              {found.slice(0, more * FEW).map((c) => (
                <PlainRow key={c.entry_id} href={`/events/${slug}/people/${encodeURIComponent(c.number)}?entry=${c.entry_id}`} title={pickField(locale, c, "name")}>
                  <span className="flex flex-wrap items-center gap-x-3">
                    <span>{[programmeName(c), c.number].join(" · ")}</span>
                    {c.photos > 0 && (
                      <span className="inline-flex items-center gap-1 font-semibold text-foreground">
                        <Images className="h-4 w-4" aria-hidden="true" />
                        {t("count", { count: c.photos })}
                      </span>
                    )}
                  </span>
                </PlainRow>
              ))}
            </PlainList>
          ) : (
            <p className={NOTHING_BOX}>{t("nobodyFound")}</p>
          )}
          {found.length > more * FEW && (
            <button type="button" onClick={() => setMore((n) => n + 1)} className={cn(BUTTON, LINE, "w-full")}>
              {t("showMore")}
            </button>
          )}
        </>
      )}
      <TextLink href={`/events/${slug}`}>{t("wholeEvent")}</TextLink>
    </div>
  );
}
