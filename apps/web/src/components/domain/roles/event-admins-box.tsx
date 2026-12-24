"use client";

import type { EventAdmin, EventAdminArea, EventAdminDid, EventAdminTeam } from "@moc-community/api-client";
import { Check, Clock, Pause, Phone, Play } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { H2, Head, NeedCard, Said, SOFT, Tag, useNames } from "@/components/domain/control/bits";
import { ControlNotes } from "@/components/domain/control/notes";
import { useControl } from "@/components/domain/control/use-control";
import { useItemDo } from "@/components/domain/control/use-item-do";
import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, DARK, DONE, LINE, PROBLEM } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { findItem, needsFor } from "@/lib/control";
import { callEventAdmin, fetchEventAdmins, stopEventAdmins } from "@/lib/events/control-api";
import { dayAndTime } from "@/lib/events/event-home";
import { takeVolunteerTask } from "@/lib/events/volunteer-api";
import { dayOf } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const TEN_MINUTES = 10 * 60_000;

type Answer = { ok: boolean; status: number; data?: unknown; errorBody?: Record<string, unknown> | null };

/** Only for the site admin: until when the event admins run the event, what they did, and to stop them
 * all at once (ADR 0016). `glance` is the page with what nobody answered and what they did. */
export function EventAdminsBox({ slug, glance, onGlance, onBack }: { slug: string; glance: boolean; onGlance: () => void; onBack: () => void }) {
  const t = useTranslations("eventAdmins");
  const locale = useLocale();
  const [data, setData] = React.useState<EventAdminTeam | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [said, setSaid] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const take = React.useCallback((res: Answer): boolean => {
    if (res.ok && res.data) {
      setData(res.data as EventAdminTeam);
      setProblem(null);
      return true;
    }
    setProblem(res.status === 0 ? "offline" : "failed");
    return false;
  }, []);
  const load = React.useCallback(async () => void take(await orOffline(fetchEventAdmins(slug))), [slug, take]);
  React.useEffect(() => {
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
  }, [load]);

  const stop = async (stopped: boolean) => {
    if (stopped && !window.confirm(t("confirmStop"))) return;
    setBusy(true);
    setSaid(null);
    const ok = take(await orOffline(stopEventAdmins(slug, stopped)));
    setBusy(false);
    if (ok) setSaid(t(stopped ? "stoppedNow" : "goesOnNow"));
  };

  const alert = problem && (
    <p role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}{" "}
      <button type="button" onClick={() => void load()} className="min-h-12 font-bold underline">
        {t("tryAgain")}
      </button>
    </p>
  );
  if (!data) return alert || null;

  const stopping = data.stopped ? (
    <div className={cn(PROBLEM, "space-y-3")}>
      <p>{t("allStopped")}</p>
      <button type="button" disabled={busy} onClick={() => void stop(false)} className={cn(BUTTON, DARK, "w-full")}>
        <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("letGoOn")}
      </button>
    </div>
  ) : (
    data.people.length > 0 && (
      <button type="button" disabled={busy} onClick={() => void stop(true)} className={cn(BUTTON, LINE, "w-full")}>
        <Pause className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("stopAll")}
      </button>
    )
  );
  if (glance) {
    return (
      <Glance slug={slug} data={data} onBack={onBack} reload={load}>
        {alert}
        {said && <Said text={said} />}
        {stopping}
      </Glance>
    );
  }

  const now = Date.now();
  const phase = !data.prepare_from
    ? "noDate"
    : now < Date.parse(data.prepare_from)
      ? "wait"
      : data.live_from && now < Date.parse(data.live_from)
        ? "prepare"
        : data.ends_at && now < Date.parse(data.ends_at)
          ? "live"
          : "over";
  return (
    <section className="space-y-3 border-t border-border pt-5">
      <h2 className={H2}>{t("title")}</h2>
      <p>
        {t(`phase.${phase}`, {
          prepare: data.prepare_from ? dayAndTime(locale, data.prepare_from) : "",
          live: data.live_from ? dayAndTime(locale, data.live_from) : "",
        })}{" "}
        {data.ends_at && phase !== "over" && t("endsBySelf", { time: dayAndTime(locale, data.ends_at) })}
      </p>
      {alert}
      {said && <Said text={said} />}
      {data.people.length > 0 && (
        <button type="button" onClick={onGlance} className={cn(BUTTON, DARK, "w-full")}>
          <Clock className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("whatTheyDid")}
        </button>
      )}
      {stopping}
    </section>
  );
}

/** One line of the history in plain words. */
function useDidText() {
  const t = useTranslations("eventAdmins");
  const tRole = useTranslations("volunteers.role");
  const tControl = useTranslations("volunteers.control");
  return React.useCallback(
    (d: EventAdminDid) => {
      const detail = d.detail as Record<string, unknown>;
      const [group, name = ""] = d.action.split(".");
      const key = `did.${group}_${name}`;
      const role = String(detail.role ?? "");
      const named = (list: unknown) => (Array.isArray(list) ? list : []).filter((c) => tControl.has(String(c))).map((c) => tControl(String(c)));
      return t(t.has(key) ? key : "did.other", {
        what: d.about,
        minutes: Math.abs(Number(detail.minutes ?? 0)),
        role: tRole.has(role) ? tRole(role) : "",
        list: [
          ...named(detail.on).map((c) => t("controlOn", { what: c })),
          ...named(detail.off).map((c) => t("controlOff", { what: c })),
        ].join(", "),
        place: String(detail.place ?? ""),
      });
    },
    [t, tControl, tRole],
  );
}

/** Whoever hears of this first and did not answer. The number is only fetched for the call. */
function CallAdmin({ slug, people, area }: { slug: string; people: readonly EventAdmin[]; area: EventAdminArea }) {
  const t = useTranslations("eventAdmins");
  const tControl = useTranslations("control");
  const locale = useLocale();
  const [numbers, setNumbers] = React.useState<Record<string, string>>({});
  const [problem, setProblem] = React.useState<string | null>(null);
  const first = people.filter((p) => p.area === area);
  const list = (first.length ? first : people).filter((p) => p.can_call);
  const call = async (id: string) => {
    setProblem(null);
    const res = await orOffline(callEventAdmin(slug, id));
    if (!res.ok || !res.data) return setProblem(res.status === 0 ? "offlineCall" : res.status === 429 ? "tooManyCalls" : "callFailed");
    const href = `tel:${res.data.phone}`;
    // Some phones open the call only from a tap: then the button is a link for the second tap.
    setNumbers((old) => ({ ...old, [id]: href }));
    window.location.assign(href);
  };
  return (
    <>
      {list.map((p) => {
        const inside = (
          <>
            <Phone className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("callAdmin", { name: pickField(locale, p, "name") })}
          </>
        );
        return numbers[p.id] ? (
          <a key={p.id} href={numbers[p.id]} className={cn(BUTTON, LINE, "w-full")}>
            {inside}
          </a>
        ) : (
          <button key={p.id} type="button" onClick={() => void call(p.id)} className={cn(BUTTON, LINE, "w-full")}>
            {inside}
          </button>
        );
      })}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {tControl(problem === "offlineCall" ? "help.offlineLimits" : `help.${problem}`)}
        </p>
      )}
    </>
  );
}

/** For the owner with a camera in the hand: only what nobody else answered. */
function Glance({
  slug,
  data,
  onBack,
  reload,
  children,
}: {
  slug: string;
  data: EventAdminTeam;
  onBack: () => void;
  reload: () => Promise<void>;
  children: React.ReactNode;
}) {
  const t = useTranslations("eventAdmins");
  const locale = useLocale();
  const tControl = useTranslations("control");
  const names = useNames();
  const did = useDidText();
  const control = useControl(slug, true);
  const { act, last, waits, undoLast, trouble } = useItemDo(
    control,
    (view) => window.location.assign(`${locale === "hi" ? "/hi" : ""}/work/events/${slug}/control#${view}`),
    () => {},
  );
  const [gone, setGone] = React.useState<number[]>([]);
  const { board, now } = control;

  React.useEffect(() => {
    const timer = setInterval(() => void reload(), 30_000);
    return () => clearInterval(timer);
  }, [reload]);

  const takeBack = async (d: EventAdminDid) => {
    if (d.undo_control) await control.undo(d.undo_control, d.about);
    else if (d.undo_task) {
      const res = await orOffline(takeVolunteerTask(slug, d.undo_task));
      if (!res.ok) return void reload();
    }
    setGone((old) => [...old, d.id]);
  };

  const needs = board ? needsFor(board, "all").filter((n) => now - Date.parse(n.since) >= TEN_MINUTES) : [];
  const withThem = board ? needsFor(board, "all").length - needs.length : 0;
  const today = dayOf(new Date(now).toISOString());

  return (
    <>
      <Head title={t("glance")} sub={t("onlyYou")} onBack={onBack} />
      <ControlNotes control={control} trouble={trouble} />
      {last && (
        <Said text={last.text} onUndo={last.id ? () => void undoLast() : undefined}>
          {waits && <p className="font-normal">{tControl("sentLater")}</p>}
        </Said>
      )}
      {board &&
        (needs.length === 0 ? (
          <div className={cn(DONE, "font-normal")}>
            <p className="flex items-center gap-2.5 font-heading text-2xl font-bold">
              <Check className="h-7 w-7 shrink-0" strokeWidth={3} aria-hidden="true" />
              {t("allFine")}
            </p>
            <p>{withThem > 0 ? t("theyHaveIt", { count: withThem }) : t("nothingForYou")}</p>
          </div>
        ) : (
          <section className="space-y-3">
            <p className="py-1">
              <Tag>{t("nobodyAnswered")}</Tag>
            </p>
            <ul className="grid gap-3">
              {needs.map((n) => {
                const at = n.item_id ? findItem(board.places, n.item_id) : null;
                return (
                  <NeedCard
                    key={n.key}
                    need={n}
                    slug={slug}
                    place={at?.place ?? board.places.find((p) => p.key === n.place) ?? null}
                    item={at?.item ?? null}
                    now={now}
                    may={board.rights.start}
                    act={act}
                  >
                    <CallAdmin slug={slug} people={data.people} area={n.area} />
                  </NeedCard>
                );
              })}
            </ul>
          </section>
        ))}
      {board && (
        <dl className="grid grid-cols-3 gap-2">
          {([["live", board.live], ["done", board.done], ["missing", board.missing]] as const).map(([k, n]) => (
            <div key={k} className={cn(SOFT, "flex flex-col-reverse")}>
              <dt className="text-muted-foreground">{t(`count.${k}`)}</dt>
              <dd className="font-heading text-2xl font-extrabold tabular-nums">{n}</dd>
            </div>
          ))}
        </dl>
      )}
      <Link href={`/work/events/${slug}/control`} className={cn(BUTTON, DARK, "w-full")}>
        {t("openControl")}
      </Link>
      <section>
        <h2 className={H2}>{t("whatTheyDid")}</h2>
        {data.did.length === 0 && <p className="py-2 text-muted-foreground">{t("nothingYet")}</p>}
        <ul className="divide-y divide-border">
          {data.did.map((d) => (
            <li key={d.id} className="flex items-center gap-3 py-2.5">
              <span className="min-w-0 flex-1">
                <span className="block break-words">{did(d)}</span>
                <span className="block break-words text-muted-foreground">
                  {[dayOf(d.at) === today ? names.time(d.at) : dayAndTime(locale, d.at), d.who].join(" · ")}
                </span>
              </span>
              {(d.undo_control || d.undo_task) && !gone.includes(d.id) && (
                <button type="button" onClick={() => void takeBack(d)} aria-label={`${t("undo")}: ${did(d)}`} className={cn(BUTTON, LINE, "min-h-12 shrink-0")}>
                  {t("undo")}
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>
      <AlertsCard slug={slug} purpose={t("alerts")} />
      {children}
    </>
  );
}
