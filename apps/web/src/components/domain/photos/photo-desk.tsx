"use client";

import type { PhotoDesk, PhotoDeskRow } from "@moc-community/api-client";
import { ArrowLeft, Images, QrCode as CodeIcon } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, LINE, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { PAGE_TITLE, SECTION_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { LoadingBox } from "@/components/ui/loading-box";
import { Switch } from "@/components/ui/switch";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { photoProblem } from "@/lib/events/entry-photos";
import { decideEntryPhoto, entryPhotoPath, fetchPhotoDesk, removeEntryPhoto, stopPhotos } from "@/lib/events/entry-photos-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** For the admins: reported photos first, then where nobody adds any, and the code to hang up. */
export function PhotoDeskPage({ slug }: { slug: string }) {
  const t = useTranslations("photos");
  const tFront = useTranslations("coverage.choose");
  const locale = useLocale();
  const signedIn = useSignedIn(`/work/events/${slug}/photos`);
  const [data, setData] = React.useState<PhotoDesk | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const [problem, setProblem] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchPhotoDesk(slug));
    if (res.ok && res.data) setData(res.data);
    setTrouble(res.ok ? null : troubleOf(res.status));
  }, [slug]);
  React.useEffect(() => {
    if (!signedIn) return;
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
  }, [signedIn, load]);

  if (!signedIn) return null;

  const act = async (request: ReturnType<typeof decideEntryPhoto>) => {
    setBusy(true);
    setProblem("");
    const res = await orOffline(request);
    setBusy(false);
    if (res.ok && res.data) setData(res.data);
    else setProblem(photoProblem(res.status, res.errorBody?.code));
  };
  const remove = async (id: string) => {
    if (!window.confirm(t("confirmRemove"))) return;
    setBusy(true);
    setProblem("");
    const res = await orOffline(removeEntryPhoto(id));
    setBusy(false);
    if (res.ok) await load();
    else setProblem(photoProblem(res.status, res.errorBody?.code));
  };

  const card = (row: PhotoDeskRow, waits: boolean) => (
    <li key={row.id} className="space-y-3 rounded-[14px] border border-border bg-card p-3.5">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={entryPhotoPath(row.id, true)}
        alt={t("altOne", { name: pickField(locale, row, "name") })}
        loading="lazy"
        className={cn("min-h-40 w-full rounded-lg bg-secondary object-contain", waits ? "max-h-96" : "max-h-52")}
      />
      <div>
        <h3 className="break-words text-[17px] font-bold">{pickField(locale, row, "name")}</h3>
        <p className="break-words text-muted-foreground">
          {[pickField(locale, row, "game"), pickField(locale, row, "group")].filter(Boolean).join(", ")}
        </p>
        {row.added_by && <p>{t("addedBy", { name: row.added_by })}</p>}
        {waits && <p className="font-semibold">{t(row.is_shown ? "stillShown" : "hiddenNow")}</p>}
      </div>
      <div className="grid grid-cols-2 gap-2">
        <button type="button" disabled={busy} onClick={() => void act(decideEntryPhoto(row.id, "SHOW"))} className={cn(BUTTON, waits ? DARK : LINE, "px-2")}>
          {t(waits ? "isFine" : "showAgain")}
        </button>
        {waits ? (
          <button type="button" disabled={busy} onClick={() => void act(decideEntryPhoto(row.id, "HIDE"))} className={cn(BUTTON, LINE, "px-2")}>
            {t("hide")}
          </button>
        ) : null}
        <button type="button" disabled={busy} onClick={() => void remove(row.id)} className={cn(BUTTON, LINE, "px-2")}>
          {t("remove")}
        </button>
        {row.added_by_id && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (window.confirm(t("confirmStopPerson", { name: row.added_by }))) void act(stopPhotos(slug, "PERSON", true, String(row.added_by_id)));
            }}
            className={cn(BUTTON, LINE, "px-2")}
          >
            {t("stopPerson")}
          </button>
        )}
      </div>
    </li>
  );

  const allow = (kind: "PERSON" | "ENTRY", rows: PhotoDesk["people"]) =>
    rows.map((row) => (
      <li key={row.id} className="flex min-h-14 items-center justify-between gap-3">
        <span className="min-w-0 break-words font-semibold">{pickField(locale, row, "name")}</span>
        <button type="button" disabled={busy} onClick={() => void act(stopPhotos(slug, kind, false, row.id))} className={cn(BUTTON, LINE, "shrink-0")}>
          {t("allow")}
        </button>
      </li>
    ));

  return (
    <div className="mx-auto max-w-xl space-y-7 pb-10">
      <header className="space-y-1">
        <Link href={`/work/events/${slug}/control`} className="inline-flex min-h-12 items-center gap-2 font-semibold text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("toControl")}
        </Link>
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        {data && <p className="text-muted-foreground">{pickField(locale, data, "event_title")}</p>}
      </header>
      {trouble && (
        <p role="alert" className={PROBLEM}>
          {t(`problem.${trouble === "denied" ? "forbidden" : "not_sent"}`)}
        </p>
      )}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`problem.${problem}`)}
        </p>
      )}
      {!data && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}
      {data && (
        <>
          <div className="space-y-2">
            <Link href={`/work/events/${slug}/print-photo-code`} className={cn(BUTTON, DARK, "w-full")}>
              <CodeIcon className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("printCode")}
            </Link>
            <Link href={`/work/events/${slug}/front-photos`} className={cn(BUTTON, LINE, "w-full")}>
              <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
              {tFront("title")}
            </Link>
            <TextLink href={`/events/${slug}/photos`}>{t("openPublic")}</TextLink>
          </div>
          <section className="space-y-3">
            <h2 className={SECTION_TITLE}>{t("reported", { count: data.reported.length })}</h2>
            {data.reported.length ? (
              <ul className="space-y-3">{data.reported.map((r) => card(r, true))}</ul>
            ) : (
              <p className="rounded-xl bg-secondary p-4">{t("nothingReported")}</p>
            )}
          </section>
          <section className="space-y-1">
            <h2 className={SECTION_TITLE}>{t("mayAdd")}</h2>
            <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3 font-semibold">
              {t("wholeEventSwitch")}
              <Switch checked={!data.stopped} disabled={busy} onCheckedChange={(on) => void act(stopPhotos(slug, "EVENT", !on))} aria-label={t("wholeEventSwitch")} />
            </label>
            {!data.stopped &&
              data.programmes.map((p) => {
                const name = [pickField(locale, p, "game"), pickField(locale, p, "group")].filter(Boolean).join(", ");
                return (
                  <label key={p.id} className="flex min-h-14 cursor-pointer items-center justify-between gap-3 border-t border-border py-1">
                    <span className="min-w-0 break-words">
                      {name}
                      <span className="block text-muted-foreground">{t("count", { count: p.photos })}</span>
                    </span>
                    <Switch checked={!p.stopped} disabled={busy} onCheckedChange={(on) => void act(stopPhotos(slug, "PROGRAMME", !on, p.id))} aria-label={name} />
                  </label>
                );
              })}
          </section>
          {data.people.length > 0 && (
            <section>
              <h2 className={SECTION_TITLE}>{t("stoppedPeople")}</h2>
              <ul className="divide-y divide-border">{allow("PERSON", data.people)}</ul>
            </section>
          )}
          {data.entries.length > 0 && (
            <section>
              <h2 className={SECTION_TITLE}>{t("stoppedEntries")}</h2>
              <ul className="divide-y divide-border">{allow("ENTRY", data.entries)}</ul>
            </section>
          )}
          {data.hidden.length > 0 && (
            <section className="space-y-3">
              <h2 className={SECTION_TITLE}>{t("hiddenPhotos")}</h2>
              <ul className="space-y-3">{data.hidden.map((r) => card(r, false))}</ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
