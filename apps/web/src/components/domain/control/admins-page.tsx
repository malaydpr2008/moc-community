"use client";

import type { EventAdmin, EventAdminArea, EventAdminDid, EventAdminTeam, FoundPerson } from "@moc-community/api-client";
import { Check, Clock, KeyRound, Pause, Phone, Play, UserPlus, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, Choice, H2, Head, MAIN, NeedCard, Said, SearchBox, SOFT, Tag, useNames } from "@/components/domain/control/bits";
import { ControlNotes } from "@/components/domain/control/notes";
import { useControl } from "@/components/domain/control/use-control";
import { useItemDo } from "@/components/domain/control/use-item-do";
import { usePeople } from "@/components/domain/control/use-people";
import { useView } from "@/components/domain/control/use-view";
import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, DARK, DONE, LINE, PROBLEM, useSignedIn } from "@/components/domain/news/bits";
import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { findItem, minutesLate, needsFor } from "@/lib/control";
import { callEventAdmin, chooseEventAdmin, fetchEventAdmins, removeEventAdmin, stopEventAdmins } from "@/lib/events/control-api";
import { dayAndTime } from "@/lib/events/event-home";
import { takeVolunteerTask } from "@/lib/events/volunteer-api";
import { dayOf } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const AREAS: EventAdminArea[] = ["PEOPLE", "GAMES", "STAGE"];
const MAY = ["volunteers", "start", "results", "news", "call"] as const;
const NOT = ["event", "games", "private", "admins"] as const;
const TEN_MINUTES = 10 * 60_000;

type Answer = { ok: boolean; status: number; data?: unknown; errorBody?: Record<string, unknown> | null };

/** Only for the owner of the site: the people who run this event, and what they did (ADR 0016). */
export function AdminsPage({ slug }: { slug: string }) {
  const t = useTranslations("eventAdmins");
  const locale = useLocale();
  const { session } = useAuth();
  const ready = useSignedIn(`/work/events/${slug}/admins`);
  const view = useView();
  const [data, setData] = React.useState<EventAdminTeam | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [said, setSaid] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const take = React.useCallback(
    (res: Answer): boolean => {
      if (res.ok && res.data) {
        setData(res.data as EventAdminTeam);
        setProblem(null);
        return true;
      }
      const code = String(res.errorBody?.code ?? "");
      setProblem(res.status === 0 ? "offline" : res.status === 401 || res.status === 403 ? "denied" : t.has(`problem.${code}`) ? code : "failed");
      return false;
    },
    [t],
  );
  const load = React.useCallback(async () => void take(await orOffline(fetchEventAdmins(slug))), [slug, take]);
  React.useEffect(() => {
    if (!ready) return;
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
  }, [ready, load]);

  const run = async (request: Promise<Answer>, text: string) => {
    setBusy(true);
    setSaid(null);
    const ok = take(await orOffline(request));
    setBusy(false);
    if (ok) {
      setSaid(text);
      view.close();
    }
  };

  const nameOf = (p: { name: string; name_hi: string }) => pickField(locale, p, "name");
  const alert = problem && (
    <p role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}{" "}
      {problem !== "denied" && (
        <button type="button" onClick={() => void load()} className="min-h-12 font-bold underline">
          {t("tryAgain")}
        </button>
      )}
    </p>
  );
  const wrap = (children: React.ReactNode) => <div className="mx-auto max-w-3xl space-y-4 pb-10">{children}</div>;

  if (!data || !session.is_global_admin) {
    return wrap(
      <>
        <Head title={t("title")} back={`/work/events/${slug}`} />
        {alert}
        {!problem && <div aria-busy="true" className="h-72 animate-pulse rounded-xl bg-secondary" />}
      </>,
    );
  }

  const stop = (stopped: boolean) => {
    if (!stopped || window.confirm(t("confirmStop"))) {
      void run(stopEventAdmins(slug, stopped), t(stopped ? "stoppedNow" : "goesOnNow"));
    }
  };
  const stopButton = data.people.length > 0 && !data.stopped && (
    <button type="button" disabled={busy} onClick={() => stop(true)} className={cn(BUTTON, LINE, "w-full")}>
      <Pause className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("stopAll")}
    </button>
  );
  const stoppedBox = data.stopped && (
    <div className={cn(PROBLEM, "space-y-3")}>
      <p>{t("allStopped")}</p>
      <button type="button" disabled={busy} onClick={() => stop(false)} className={cn(BUTTON, DARK, "w-full")}>
        <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("letGoOn")}
      </button>
    </div>
  );

  if (view.name === "choose") {
    return wrap(
      <ChooseAdmin
        slug={slug}
        busy={busy}
        alert={alert}
        taken={data.people.map((p) => p.member_id)}
        onBack={view.close}
        onChoose={(person, area) =>
          void run(chooseEventAdmin(slug, person.id, area), t("chosen", { name: nameOf(person) }))
        }
      />,
    );
  }
  if (view.name === "today") {
    return wrap(
      <Glance slug={slug} data={data} onBack={view.close} reload={load}>
        {stoppedBox || stopButton}
      </Glance>,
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

  return wrap(
    <>
      <Head title={t("title")} sub={t("onlyYou")} back={`/work/events/${slug}`} />
      {alert}
      {said && <Said text={said} />}
      {stoppedBox || (
        <p className={phase === "live" || phase === "prepare" ? DONE : SOFT}>
          {t(`phase.${phase}`, {
            prepare: data.prepare_from ? dayAndTime(locale, data.prepare_from) : "",
            live: data.live_from ? dayAndTime(locale, data.live_from) : "",
          })}
        </p>
      )}
      {data.people.length === 0 && <p>{t("nobody")}</p>}
      <ul className="grid gap-3">
        {data.people.map((p) => (
          <AdminCard
            key={p.id}
            person={p}
            last={data.did.find((d) => d.who === p.name) ?? null}
            busy={busy}
            onArea={(area) => void run(chooseEventAdmin(slug, p.member_id, area), t("areaSaved", { name: nameOf(p) }))}
            onRemove={() => {
              if (window.confirm(t("confirmRemove", { name: nameOf(p) }))) {
                void run(removeEventAdmin(slug, p.id), t("removed", { name: nameOf(p) }));
              }
            }}
          />
        ))}
      </ul>
      {data.people.length > 0 && <p>{t("allSame")}</p>}
      <button
        type="button"
        onClick={() => {
          setSaid(null);
          view.open("choose");
        }}
        className={cn(BUTTON, data.people.length < 3 ? MAIN : LINE, "w-full")}
      >
        <UserPlus className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("choose")}
      </button>
      {data.people.length > 0 && (
        <button type="button" onClick={() => view.open("today")} className={cn(BUTTON, DARK, "w-full")}>
          <Clock className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("whatTheyDid")}
        </button>
      )}
      {stopButton}
      {data.ends_at && <p className="text-muted-foreground">{t("endsBySelf", { time: dayAndTime(locale, data.ends_at) })}</p>}
    </>,
  );
}

function AdminCard({
  person,
  last,
  busy,
  onArea,
  onRemove,
}: {
  person: EventAdmin;
  last: EventAdminDid | null;
  busy: boolean;
  onArea: (area: EventAdminArea) => void;
  onRemove: () => void;
}) {
  const t = useTranslations("eventAdmins");
  const locale = useLocale();
  const names = useNames();
  const [open, setOpen] = React.useState(false);
  const did = useDidText();
  return (
    <li className={CARD}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="break-words text-lg font-bold leading-6">{pickField(locale, person, "name")}</h2>
          <p className="break-words text-muted-foreground">{pickField(locale, person, "village_unit")}</p>
        </div>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={cn(BUTTON, LINE, "min-h-12 shrink-0")}>
          {t("change")}
        </button>
      </div>
      <p className="font-semibold">{t("firstFor", { area: t(`area.${person.area}`) })}</p>
      {last && (
        <p className="break-words text-muted-foreground">
          {did(last)}, {dayOf(last.at) === dayOf(new Date().toISOString()) ? names.time(last.at) : dayAndTime(locale, last.at)}
        </p>
      )}
      {open && (
        <div className="space-y-3 border-t border-border pt-3">
          <Choice
            label={t("firstForTitle")}
            columns={1}
            value={person.area}
            onPick={(area) => {
              if (!busy && area !== person.area) onArea(area);
            }}
            options={AREAS.map((a) => ({ value: a, text: t(`area.${a}`) }))}
          />
          <button type="button" disabled={busy} onClick={onRemove} className={cn(BUTTON, LINE, "w-full text-destructive")}>
            {t("remove")}
          </button>
        </div>
      )}
    </li>
  );
}

function ChooseAdmin({
  slug,
  taken,
  busy,
  alert,
  onBack,
  onChoose,
}: {
  slug: string;
  taken: string[];
  busy: boolean;
  alert: React.ReactNode;
  onBack: () => void;
  onChoose: (person: FoundPerson, area: EventAdminArea) => void;
}) {
  const t = useTranslations("eventAdmins");
  const locale = useLocale();
  const [text, setText] = React.useState("");
  const [person, setPerson] = React.useState<FoundPerson | null>(null);
  const [area, setArea] = React.useState<EventAdminArea>("PEOPLE");
  const { people, searching, offline } = usePeople(slug, "event-admins", text);
  const list = people.filter((p) => !taken.includes(p.id));
  return (
    <>
      <Head title={t("chooseTitle")} sub={t("onlyThisEvent")} onBack={onBack} />
      {alert}
      <section className="space-y-2">
        <h2 className={H2}>{t("who")}</h2>
        <SearchBox label={t("search")} value={text} onChange={setText} />
        <ul className="grid gap-2">
          {list.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                aria-pressed={person?.id === p.id}
                onClick={() => setPerson(p)}
                className={cn(
                  BUTTON,
                  "w-full flex-col items-start gap-0 py-2 text-left",
                  person?.id === p.id ? "border border-foreground bg-foreground text-background" : LINE,
                )}
              >
                {pickField(locale, p, "name")}
                <span className="text-base font-normal opacity-80">{pickField(locale, p, "village_unit")}</span>
              </button>
            </li>
          ))}
        </ul>
        {text.trim().length > 1 && !searching && list.length === 0 && (
          <p className={SOFT}>{t(offline ? "problem.offline" : "noOne")}</p>
        )}
        <p className="text-muted-foreground">{t("signInFirst")}</p>
      </section>
      <section className="space-y-2">
        <h2 className={H2}>{t("firstForTitle")}</h2>
        <Choice
          label={t("firstForTitle")}
          columns={1}
          value={area}
          onPick={setArea}
          options={AREAS.map((a) => ({ value: a, text: t(`area.${a}`) }))}
        />
      </section>
      {person && (
        <button type="button" disabled={busy} onClick={() => onChoose(person, area)} className={cn(BUTTON, MAIN, "min-h-15 w-full py-2")}>
          <KeyRound className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("make", { name: pickField(locale, person, "name") })}
        </button>
      )}
      <section className="space-y-2 border-t border-border pt-4">
        <h2 className={H2}>{t("theyMay")}</h2>
        <ul className="space-y-2">
          {MAY.map((k) => (
            <li key={k} className="flex items-start gap-2.5">
              <Check className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700 dark:text-emerald-400" strokeWidth={3} aria-hidden="true" />
              {t(`may.${k}`)}
            </li>
          ))}
        </ul>
      </section>
      <section className="space-y-2 border-t border-border pt-4">
        <h2 className={H2}>{t("onlyYouMay")}</h2>
        <ul className="space-y-2">
          {NOT.map((k) => (
            <li key={k} className="flex items-start gap-2.5">
              <X className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" strokeWidth={2.5} aria-hidden="true" />
              {t(`not.${k}`)}
            </li>
          ))}
        </ul>
      </section>
    </>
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
  const [later, setLater] = React.useState<Record<string, number>>({});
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

  const needs = board ? needsFor(board, "all").filter((n) => now - Date.parse(n.since) >= TEN_MINUTES && (later[n.key] ?? 0) < now) : [];
  const withThem = board ? needsFor(board, "all").length - needs.length : 0;
  const late = board ? board.places.filter((p) => p.items.some((i) => minutesLate(i, now) > 0) && !p.items.some((i) => i.status === "LIVE")).length : 0;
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
                    gives={false}
                    may={board.rights.start}
                    act={act}
                    onLater={() => setLater((old) => ({ ...old, [n.key]: now + 15 * 60_000 }))}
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
          {([["live", board.live], ["done", board.done], ["late", late]] as const).map(([k, n]) => (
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
