"use client";

import type { EntryPhoto, GalleryPhoto } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useView } from "@/components/domain/control/use-view";
import { Shot } from "@/components/domain/coverage/shot";
import { BUTTON, LINE } from "@/components/domain/news/bits";
import { PhotoView } from "@/components/domain/photos/photo-view";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { linkHref } from "@/lib/events/coverage-api";
import { entryPhotoPath } from "@/lib/events/entry-photos-api";
import { choosesPhotos, leadsEvent } from "@/lib/leads";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FIRST = 8;
const MORE = 24;

/** The photos themselves, newest first, each with its name. A tap opens one large, and from there the next. */
export function PhotoWall({
  slug,
  eventId,
  shares,
  photos,
  onHide,
}: {
  slug: string;
  eventId: string;
  /** False for a test event: nobody else can open its links. */
  shares: boolean;
  photos: GalleryPhoto[];
  /** Reported, removed or taken off by this person. */
  onHide: (id: string) => void;
}) {
  const t = useTranslations("photos");
  const locale = useLocale();
  const { session } = useAuth();
  const view = useView(true);
  const [count, setCount] = React.useState(FIRST);
  const leads = leadsEvent(session, eventId);
  const openId = view.name === "photo" ? view.id : null;
  const show = (id: string | null) => (id === null ? view.close() : openId ? view.swap(`photo/${id}`) : view.open(`photo/${id}`));
  const programme = (p?: GalleryPhoto) => [pickField(locale, p, "game"), pickField(locale, p, "group")].filter(Boolean).join(", ");

  return (
    <section className="space-y-3">
      <h2 className={SECTION_TITLE}>{t("newest")}</h2>
      <ul className="grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-3">
        {photos.slice(0, count).map((p, i) => {
          const name = pickField(locale, p, "name");
          return (
            <li key={p.id} className="min-w-0">
              <Shot
                src={entryPhotoPath(p.id, true)}
                alt={t("altOne", { name })}
                ratio={1}
                small
                eager={i < 2}
                onOpen={() => show(p.id)}
                className="rounded-lg"
              />
              <p className="mt-1.5 line-clamp-2 break-words font-semibold leading-snug">{name}</p>
              <p className="truncate text-base text-muted-foreground">{pickField(locale, p, "game")}</p>
            </li>
          );
        })}
      </ul>
      {photos.length > count && (
        <button type="button" onClick={() => setCount((n) => n + MORE)} className={cn(BUTTON, LINE, "w-full")}>
          {t("morePhotos")}
        </button>
      )}
      <PhotoView
        slug={slug}
        name=""
        photos={photos.map((p) => ({ id: p.id, can_remove: leads, added_by: "", added_by_id: null }))}
        openId={openId}
        onOpen={show}
        isAdmin={leads}
        takesOff={choosesPhotos(session, eventId)}
        about={(photo: EntryPhoto) => {
          const one = photos.find((p) => p.id === photo.id);
          const name = pickField(locale, one, "name");
          return {
            name,
            words: [pickField(locale, one, "village"), programme(one)].filter(Boolean).join(", "),
            href: one?.number ? `/events/${slug}/people/${one.number}` : "",
            share: shares ? { title: `${programme(one)}: ${name}`, path: linkHref(slug, "photos", photo.id) } : null,
          };
        }}
        onChanged={async (id) => onHide(id)}
      />
    </section>
  );
}
