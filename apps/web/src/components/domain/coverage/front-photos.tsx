"use client";

import type { FrontPhoto, FrontPhotoChange, FrontPhotos } from "@moc-community/api-client";
import { ArrowLeft, Check, ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Shot } from "@/components/domain/coverage/shot";
import { BUTTON, DARK, LINE, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { BackLink } from "@/components/domain/way-back";
import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { chooseFrontPhotos, fetchFrontPhotos } from "@/lib/events/coverage-api";
import { photoProblem } from "@/lib/events/entry-photos";
import { entryPhotoPath } from "@/lib/events/entry-photos-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** What was saved last: the sentence about it, and the way back. */
interface Done {
  words: string;
  undo: FrontPhotoChange[];
  /** Tapped again after "Undo", so that one wrong tap does not cost the whole choice. */
  chosen: string[];
}

/** For admins and journalists: which photos of the participants stand on the front page (spec 075, ADR 0027). */
export function FrontPhotosPage({ slug }: { slug: string }) {
  const t = useTranslations("coverage.choose");
  const tCoverage = useTranslations("coverage");
  const tPhotos = useTranslations("photos");
  const tNav = useTranslations("nav");
  const locale = useLocale();
  const signedIn = useSignedIn(`/work/events/${slug}/front-photos`);
  const [data, setData] = React.useState<FrontPhotos | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const [tapped, setTapped] = React.useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const [done, setDone] = React.useState<Done | null>(null);

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchFrontPhotos(slug));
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

  const fresh = data?.new ?? [];
  // Somebody else may have looked at one of them meanwhile.
  const chosen = fresh.filter((p) => tapped.has(p.id));

  const save = async (changes: FrontPhotoChange[], next: Done | null, choice: string[] = []) => {
    setBusy(true);
    setProblem("");
    const res = await orOffline(chooseFrontPhotos(slug, changes));
    setBusy(false);
    if (!res.ok || !res.data) {
      setProblem(photoProblem(res.status, res.errorBody?.code));
      return;
    }
    setData(res.data);
    setTapped(new Set(choice));
    setDone(next);
  };
  const back = (changes: FrontPhotoChange[]) => changes.map(({ id, front, was }) => ({ id, front: was, was: front }));

  /** The new photos on the screen are looked at now, also those that nobody tapped. */
  const saveNew = () => {
    const ids = new Set(chosen.map((p) => p.id));
    const changes = fresh.map((p): FrontPhotoChange => ({ id: p.id, front: ids.has(p.id) ? "ON" : "OFF", was: "NEW" }));
    void save(changes, { words: ids.size ? t("shown", { count: ids.size }) : t("noneShown"), undo: back(changes), chosen: [...ids] });
  };
  /** One photo of the lists below: at once, and what is tapped above stays. */
  const move = (photo: FrontPhoto, front: "ON" | "OFF") => {
    const changes: FrontPhotoChange[] = [{ id: photo.id, front, was: front === "ON" ? "OFF" : "ON" }];
    const still = chosen.map((p) => p.id);
    void save(changes, { words: front === "ON" ? t("shown", { count: 1 }) : t("takenOff"), undo: back(changes), chosen: still }, still);
  };

  const tile = (photo: FrontPhoto, onTap: () => void, on?: boolean) => (
    <li key={photo.id} className={cn("rounded-[10px]", on && "ring-4 ring-foreground")}>
      <Shot
        src={entryPhotoPath(photo.id, true)}
        alt={[
          tPhotos("altOne", { name: pickField(locale, photo, "name") }),
          [pickField(locale, photo, "game"), pickField(locale, photo, "group")].filter(Boolean).join(", "),
        ]
          .filter(Boolean)
          .join(", ")}
        ratio={1}
        small
        pressed={on}
        disabled={busy}
        onOpen={onTap}
        className="rounded-[10px]"
      >
        {on !== undefined && (
          <span
            aria-hidden="true"
            className={cn(
              "absolute right-1.5 top-1.5 flex h-[30px] w-[30px] items-center justify-center rounded-full border-2 border-white",
              on ? "bg-stone-900 text-white" : "bg-stone-900/35",
            )}
          >
            {on && <Check className="h-[18px] w-[18px]" strokeWidth={3} />}
          </span>
        )}
      </Shot>
    </li>
  );
  const grid = (tiles: React.ReactNode) => <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">{tiles}</ul>;
  const part = (title: string, hint: string, photos: FrontPhoto[], front: "ON" | "OFF") =>
    photos.length > 0 && (
      <details className="group border-t border-border">
        <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
          <h2 className={cn(SECTION_TITLE, "flex-1")}>{title}</h2>
          <ChevronDown className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
        </summary>
        <div className="space-y-3 pb-4">
          <p>{hint}</p>
          {grid(photos.map((p) => tile(p, () => move(p, front))))}
        </div>
      </details>
    );

  return (
    <div className="mx-auto max-w-2xl">
      {/* Black always means: only staff sees this. */}
      <header className="-mx-4 -mt-5 flex min-h-15 items-center bg-stone-900 py-1 pl-1 pr-4 text-white sm:mx-0 sm:mt-0 sm:rounded-xl dark:bg-stone-800">
        <BackLink
          href={`/events/${slug}`}
          aria-label={tNav("back")}
          className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white dark:hover:bg-stone-700"
        >
          <ArrowLeft className="h-6 w-6" aria-hidden="true" />
        </BackLink>
        <h1 className="min-w-0 break-words font-heading text-[19px] font-extrabold leading-[25px]">{t("title")}</h1>
      </header>

      <div className="space-y-3.5 pt-4">
        {trouble && (
          <div role="alert" className={cn(PROBLEM, "space-y-3")}>
            <p>{trouble === "denied" ? tPhotos("problem.forbidden") : t("loadFailed")}</p>
            {trouble !== "denied" && (
              <button type="button" onClick={() => void load()} className={cn(BUTTON, LINE, "w-full text-foreground")}>
                {tCoverage("again")}
              </button>
            )}
          </div>
        )}
        {!data && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}
        {data && (
          <>
            <p>
              {fresh.length > 0
                ? t.rich("intro", { count: data.new_count, b: (words) => <strong>{words}</strong> })
                : t("nothingNew")}
            </p>
            {fresh.length > 0 &&
              grid(
                fresh.map((p) =>
                  tile(
                    p,
                    () => {
                      setDone(null);
                      setTapped((before) => {
                        const next = new Set(before);
                        if (!next.delete(p.id)) next.add(p.id);
                        return next;
                      });
                    },
                    tapped.has(p.id),
                  ),
                ),
              )}
            {fresh.length > 0 && chosen.length === 0 && (
              <button type="button" disabled={busy} onClick={saveNew} className={cn(BUTTON, LINE, "w-full")}>
                {t("noneOfThese")}
              </button>
            )}
            <p className="text-muted-foreground">{t("nobodyHasTo")}</p>
            <div>
              {part(t("on"), t("onHint"), data.on, "OFF")}
              {part(t("other"), t("otherHint"), data.other, "ON")}
            </div>
          </>
        )}
      </div>

      {data && (problem || done || fresh.length > 0) && (
        <div className="sticky bottom-[calc(4rem+env(safe-area-inset-bottom))] z-20 -mx-4 mt-4 space-y-2 border-t border-border bg-background px-4 py-3 sm:mx-0 sm:px-0 lg:bottom-0">
          {problem && (
            <p role="alert" className={PROBLEM}>
              {tPhotos(`problem.${problem}`)}
            </p>
          )}
          <div role="status" className="empty:hidden">
            {done && (
              <div className="flex min-h-14 items-center gap-2.5">
                <Check className="h-6 w-6 shrink-0 text-success" strokeWidth={3} aria-hidden="true" />
                <strong className="min-w-0 flex-1">{done.words}</strong>
                <button type="button" disabled={busy} onClick={() => void save(done.undo, null, done.chosen)} className={cn(BUTTON, LINE, "shrink-0")}>
                  {t("undo")}
                </button>
              </div>
            )}
          </div>
          {fresh.length > 0 && (chosen.length > 0 || !done) && (
            <button
              type="button"
              disabled={busy || chosen.length === 0}
              onClick={saveNew}
              className={cn(BUTTON, "min-h-14 w-full", chosen.length ? DARK : "bg-secondary text-foreground disabled:opacity-100")}
            >
              {chosen.length ? t("show", { count: chosen.length }) : t("atLeastOne")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
