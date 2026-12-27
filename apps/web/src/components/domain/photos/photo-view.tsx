"use client";

import type { EntryPhoto, PhotoChoice } from "@moc-community/api-client";
import { ChevronLeft, ChevronRight, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { BUTTON, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { TextLink } from "@/components/domain/site/plain-list";
import { useShare, type ShareContent } from "@/components/domain/use-share";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { chooseFrontPhotos } from "@/lib/events/coverage-api";
import { findChoices, photoProblem } from "@/lib/events/entry-photos";
import {
  decideEntryPhoto,
  entryPhotoPath,
  fetchPhotoChoices,
  removeEntryPhoto,
  reportEntryPhoto,
  stopPhotos,
} from "@/lib/events/entry-photos-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type Answer = { ok: boolean; status: number; errorBody?: { code?: unknown } | null };

/** What the front page knows about a photo: who it is, the page with all their photos, and what to share. */
export interface AboutPhoto {
  name: string;
  words: string;
  href: string;
  share: ShareContent | null;
}

function SharePhoto({ share }: { share: ShareContent }) {
  const t = useTranslations("share");
  const { copied, shareNow } = useShare(share);
  return (
    <button type="button" onClick={() => void shareNow()} className={cn(BUTTON, LINE)}>
      <Share2 className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span role="status">{t(copied ? "copied" : "button")}</span>
    </button>
  );
}

/** One photo, large, with what this person may do about it. */
export function PhotoView({
  slug,
  name,
  photos,
  openId,
  onOpen,
  isAdmin,
  onChanged,
  share,
  about,
  takesOff = false,
}: {
  slug: string;
  name: string;
  photos: EntryPhoto[];
  openId: string | null;
  onOpen: (id: string | null) => void;
  isAdmin: boolean;
  onChanged: (id: string) => Promise<void>;
  share?: (photo: EntryPhoto) => ShareContent;
  /** On the front page each photo is of somebody else. */
  about?: (photo: EntryPhoto) => AboutPhoto;
  /** For admins and journalists there. */
  takesOff?: boolean;
}) {
  const t = useTranslations("photos");
  const tCoverage = useTranslations("coverage");
  const { session } = useAuth();
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const [moving, setMoving] = React.useState(false);
  const at = photos.findIndex((p) => p.id === openId);
  const photo = photos[at];
  const who = photo && about?.(photo);
  const called = who ? who.name : name;
  const sends = photo && (who ? who.share : share?.(photo));
  const writes =
    isAdmin || (session.profile?.roles ?? []).some((r) => r.role === "JOURNALIST" || r.role === "TRUSTED_WRITER");

  React.useEffect(() => {
    setProblem("");
    setMoving(false);
  }, [openId]);

  const act = async (question: string, request: () => Promise<Answer>) => {
    if (!photo || (question && !window.confirm(question))) return;
    setBusy(true);
    setProblem("");
    const res = await orOffline(request());
    setBusy(false);
    if (!res.ok) {
      setProblem(photoProblem(res.status, res.errorBody?.code));
      return;
    }
    onOpen(null);
    await onChanged(photo.id);
  };

  return (
    <Sheet open={photo !== undefined} onOpenChange={(open) => !open && onOpen(null)}>
      <SheetContent className="max-w-2xl gap-3 overflow-y-auto p-4" aria-describedby={undefined}>
        {photo && (
          <>
            <div className="pr-12">
              <SheetTitle className={cn("flex items-center break-words text-lg", !who && "min-h-12")}>{called}</SheetTitle>
              {who?.words && <p className="break-words text-muted-foreground">{who.words}</p>}
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              key={photo.id}
              src={entryPhotoPath(photo.id)}
              alt={who ? t("altOne", { name: called }) : t("alt", { name, number: at + 1 })}
              className="max-h-[65dvh] min-h-40 w-full rounded-lg bg-secondary object-contain"
            />
            {photos.length > 1 && (
              <div className="grid grid-cols-[3.5rem_1fr_3.5rem] items-center text-center">
                <button type="button" disabled={at === 0} aria-label={t("before")} onClick={() => onOpen(photos[at - 1]?.id ?? null)} className={cn(BUTTON, LINE, "px-0")}>
                  <ChevronLeft className="h-6 w-6" aria-hidden="true" />
                </button>
                <span>{t("numberOf", { number: at + 1, count: photos.length })}</span>
                <button type="button" disabled={at === photos.length - 1} aria-label={t("after")} onClick={() => onOpen(photos[at + 1]?.id ?? null)} className={cn(BUTTON, LINE, "px-0")}>
                  <ChevronRight className="h-6 w-6" aria-hidden="true" />
                </button>
              </div>
            )}
            {who?.href && <TextLink href={who.href}>{tCoverage("allPhotosOf", { name: called })}</TextLink>}
            {isAdmin && photo.added_by && <p>{t("addedBy", { name: photo.added_by })}</p>}
            {problem && (
              <p role="alert" className={PROBLEM}>
                {t(`problem.${problem}`)}
              </p>
            )}
            <div className="grid gap-2 sm:grid-cols-2">
              {sends && <SharePhoto key={photo.id} share={sends} />}
              {writes && (
                <Link href={`/work/events/${slug}/news/new?photo=${photo.id}`} className={cn(BUTTON, LINE)}>
                  {t("useInNews")}
                </Link>
              )}
              {takesOff && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void act("", () => chooseFrontPhotos(slug, [{ id: photo.id, front: "OFF", was: "ON" }]))}
                  className={cn(BUTTON, LINE)}
                >
                  {tCoverage("takeOff")}
                </button>
              )}
              {!isAdmin && (
                <button type="button" disabled={busy} onClick={() => void act(t("confirmReport"), () => reportEntryPhoto(photo.id))} className={cn(BUTTON, LINE)}>
                  {t("report")}
                </button>
              )}
              {photo.can_remove && (
                <button type="button" disabled={busy} onClick={() => void act(t("confirmRemove"), () => removeEntryPhoto(photo.id))} className={cn(BUTTON, LINE)}>
                  {t("remove")}
                </button>
              )}
              {isAdmin && (
                <button type="button" aria-expanded={moving} disabled={busy} onClick={() => setMoving((v) => !v)} className={cn(BUTTON, LINE)}>
                  {t("wrongPerson")}
                </button>
              )}
              {isAdmin && photo.added_by_id && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void act(t("confirmStopPerson", { name: photo.added_by }), () => stopPhotos(slug, "PERSON", true, String(photo.added_by_id)))}
                  className={cn(BUTTON, LINE)}
                >
                  {t("stopPerson")}
                </button>
              )}
            </div>
            {moving && <ChooseEntry slug={slug} onChoose={(card) => void act("", () => decideEntryPhoto(photo.id, "MOVE", card.entry_id))} />}
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

function ChooseEntry({ slug, onChoose }: { slug: string; onChoose: (card: PhotoChoice) => void }) {
  const t = useTranslations("photos");
  const locale = useLocale();
  const [cards, setCards] = React.useState<PhotoChoice[] | null>(null);
  const [failed, setFailed] = React.useState(false);
  const [text, setText] = React.useState("");

  React.useEffect(() => {
    let active = true;
    void orOffline(fetchPhotoChoices(slug)).then((res) => {
      if (!active) return;
      if (res.ok && res.data) setCards(res.data);
      else setFailed(true);
    });
    return () => {
      active = false;
    };
  }, [slug]);

  const found = text.trim() ? findChoices(cards ?? [], text) : [];
  return (
    <div className="space-y-2">
      <label className="block space-y-1.5">
        <span className="font-semibold">{t("rightPerson")}</span>
        <input type="search" value={text} onChange={(e) => setText(e.target.value)} className={cn(INPUT, "min-h-13")} />
      </label>
      {failed && <p role="alert" className={PROBLEM}>{t("problem.not_sent")}</p>}
      {cards && text.trim() && !found.length && <p>{t("nobodyFound")}</p>}
      <ul className="space-y-2">
        {found.slice(0, 8).map((card) => (
          <li key={card.entry_id}>
            <button type="button" onClick={() => onChoose(card)} className={cn(BUTTON, LINE, "w-full flex-col items-start gap-0 py-2 text-left")}>
              <span>{pickField(locale, card, "name")}</span>
              <span className="text-base font-normal">
                {[pickField(locale, card, "game"), pickField(locale, card, "group"), card.number].filter(Boolean).join(" · ")}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
