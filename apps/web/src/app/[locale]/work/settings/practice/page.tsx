"use client";

import type { PracticeEvent } from "@moc-community/api-client";
import { CalendarDays, HandHeart, RotateCcw, SlidersHorizontal, Trash2, UserCog, WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { CARD, H2, SOFT, Tag } from "@/components/domain/control/bits";
import { BUTTON, DARK, DONE, LINE, PROBLEM, useSignedIn } from "@/components/domain/news/bits";
import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import { getPracticeEvent, makePracticeEvent, removePracticeEvent } from "@/lib/events/clean-up-api";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type Ask = "again" | "remove";
const ICON = "h-5 w-5 shrink-0";

/** Spec 054 story 5: a hidden event with made-up people, to try everything; Admins only. */
export default function PracticePage() {
  const t = useTranslations("practice");
  const { session, isLoading } = useAuth();
  const ready = useSignedIn("/work/settings/practice");
  const { isOnline, syncNow } = useSync();
  const [event, setEvent] = React.useState<PracticeEvent | null>(null);
  const [ask, setAsk] = React.useState<Ask | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [note, setNote] = React.useState<"made" | "again" | "removed" | "failed" | null>(null);

  React.useEffect(() => {
    if (!ready || !session.is_global_admin) return;
    let here = true;
    void getPracticeEvent().then((res) => {
      if (!here) return;
      if (res.ok && res.data) setEvent(res.data);
      else setNote("failed");
    });
    return () => {
      here = false;
    };
  }, [ready, session.is_global_admin]);

  if (isLoading || !ready) return null;
  if (!session.is_global_admin) return <p>{t("adminsOnly")}</p>;

  const run = async (what: "made" | Ask) => {
    setBusy(true);
    setNote(null);
    const res = await (what === "remove" ? removePracticeEvent() : makePracticeEvent());
    setBusy(false);
    setAsk(null);
    if (!res.ok || !res.data) return setNote("failed");
    setEvent(res.data);
    setNote(what === "remove" ? "removed" : what);
    void syncNow();
  };

  const go = (page: string, text: string, icon: React.ReactNode, dark = false) => (
    <Link href={`/work/events/${event?.slug}/${page}`} className={cn(BUTTON, dark ? DARK : LINE, "w-full")}>
      {icon}
      {text}
    </Link>
  );

  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10 text-base">
      <TextLink href="/work">{t("back")}</TextLink>
      <div className="space-y-1.5">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="text-muted-foreground">{t("intro")}</p>
      </div>

      {note && (
        <p role={note === "failed" ? "alert" : "status"} className={note === "failed" ? PROBLEM : DONE}>
          {t(`note.${note}`)}
        </p>
      )}
      {!isOnline && (
        <p className={cn(SOFT, "flex items-center gap-2")}>
          <WifiOff className={ICON} aria-hidden="true" />
          {t("offline")}
        </p>
      )}

      {!event ? (
        note !== "failed" && <LoadingBox className="h-48 rounded-xl bg-secondary" />
      ) : !event.slug ? (
        <button type="button" disabled={busy || !isOnline} onClick={() => void run("made")} className={cn(BUTTON, DARK, "w-full")}>
          {t(busy ? "making" : "make")}
        </button>
      ) : (
        <>
          <section className={CARD}>
            <div className="flex items-start justify-between gap-3">
              <h2 className={H2}>{t("ready")}</h2>
              <Tag>{t("tag")}</Tag>
            </div>
            <p>{t("size", { games: event.games, matches: event.matches })}</p>
            {event.over && <p className="font-semibold">{t("over")}</p>}
            <div className="grid gap-2">
              {go("control", t("openControl"), <SlidersHorizontal className={ICON} aria-hidden="true" />, true)}
              <Link href={`/events/${event.slug}`} className={cn(BUTTON, LINE, "w-full")}>
                <CalendarDays className={ICON} aria-hidden="true" />
                {t("openPages")}
              </Link>
              {go("admins", t("openAdmins"), <UserCog className={ICON} aria-hidden="true" />)}
              {go("volunteers", t("openVolunteers"), <HandHeart className={ICON} aria-hidden="true" />)}
            </div>
          </section>

          <section className="space-y-2">
            {ask ? (
              <div className={cn(SOFT, "space-y-3")}>
                <p className="font-semibold">{t(`ask.${ask}`)}</p>
                <div className="grid grid-cols-2 gap-2">
                  <button type="button" disabled={busy} onClick={() => setAsk(null)} className={cn(BUTTON, LINE)}>
                    {t("no")}
                  </button>
                  <button type="button" disabled={busy || !isOnline} onClick={() => void run(ask)} className={cn(BUTTON, DARK)}>
                    {t(busy ? "wait" : `yes.${ask}`)}
                  </button>
                </div>
              </div>
            ) : (
              <>
                <button type="button" disabled={!isOnline} onClick={() => setAsk("again")} className={cn(BUTTON, LINE, "w-full")}>
                  <RotateCcw className={ICON} aria-hidden="true" />
                  {t("again")}
                </button>
                <button type="button" disabled={!isOnline} onClick={() => setAsk("remove")} className={cn(BUTTON, LINE, "w-full text-destructive")}>
                  <Trash2 className={ICON} aria-hidden="true" />
                  {t("remove")}
                </button>
              </>
            )}
          </section>
        </>
      )}

      <section className="space-y-2">
        <h2 className={H2}>{t("goodToKnow")}</h2>
        <ul className="list-disc space-y-1.5 pl-5">
          {(["hidden", "noPhones", "alerts", "updates", "removeBefore"] as const).map((k) => (
            <li key={k}>{t(`know.${k}`)}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
