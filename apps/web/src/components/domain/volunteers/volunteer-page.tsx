"use client";

import type { MyVolunteering } from "@moc-community/api-client";
import { CalendarDays, Check, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { GoogleMark } from "@/components/domain/google-mark";
import { AlertsCard } from "@/components/domain/live/my-event";
import { ShareButton } from "@/components/domain/ShareButton";
import { NOTHING_BOX, PAGE_TITLE, SECTION_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { MyScoringBox } from "@/components/domain/volunteers/my-scoring";
import { TeamGroup } from "@/components/domain/volunteers/team-group";
import { orOffline } from "@/lib/connection";
import { halfDays, keepTask, keptTask, mayScore, TASKS, taskState, toggled, type Task } from "@/lib/events/volunteers";
import { fetchMyVolunteering, offerHelp } from "@/lib/events/volunteer-api";
import { missingFields, signInHref, welcomePath } from "@/lib/join";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type Problem = "offline" | "failed" | "task_closed" | "already_answered" | "tooMany";

const ROW = "flex min-h-16 w-full items-center gap-3 rounded-xl px-3.5 py-2 text-left";
const RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

const tapKey = (slug: string) => `moc:volunteer:${slug}`;

function tab(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

/** Volunteer with one tap (spec 051, story 1). A visitor signs in once and the request goes out after it. */
export function VolunteerPage({ slug }: { slug: string }) {
  const t = useTranslations("volunteer");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [mine, setMine] = React.useState<MyVolunteering | null>(null);
  const [problem, setProblem] = React.useState<Problem | null>(null);
  const [asked, setAsked] = React.useState<Task | null>(null);
  // Matches can be chosen only once the server knows about the offer to score.
  const [scores, setScores] = React.useState(false);
  // On top for who comes back to it. Right after the tap it opens below, so the list does not jump away.
  const [onTop, setOnTop] = React.useState(false);
  // What the server said last; a refused change goes back to it.
  const saved = React.useRef<MyVolunteering | null>(null);
  const queue = React.useRef<Promise<void>>(Promise.resolve());
  const latest = React.useRef(0);

  const signInBox = React.useRef<HTMLElement>(null);
  React.useEffect(() => {
    if (asked) signInBox.current?.scrollIntoView({ block: "center" });
  }, [asked]);

  const here = `${locale === "hi" ? "/hi" : ""}/events/${slug}/volunteer`;
  const profile = session.authenticated ? session.profile : null;
  const personId = profile?.id;
  const noName = profile ? missingFields(profile).includes("name") : false;

  const send = React.useCallback(
    (next: MyVolunteering) => {
      setProblem(null);
      setMine(next);
      const turn = ++latest.current;
      // One after the other: quick taps must reach the server in the order they were made.
      queue.current = queue.current.then(async () => {
        if (turn !== latest.current) return;
        const res = await orOffline(offerHelp(slug, { tasks: next.tasks, half_days: next.half_days }));
        if (res.ok && res.data) {
          saved.current = res.data;
          setScores(mayScore(res.data));
        }
        if (turn !== latest.current) return;
        setMine(saved.current);
        if (!res.ok) {
          const code = String(res.errorBody?.code ?? "");
          setProblem(
            res.status === 0
              ? "offline"
              : code === "task_closed" || code === "already_answered"
                ? code
                : res.status === 429
                  ? "tooMany"
                  : "failed",
          );
        }
      });
    },
    [slug],
  );

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchMyVolunteering(slug));
    if (!res.ok || !res.data) return setProblem(res.status === 0 ? "offline" : "failed");
    setProblem(null);
    saved.current = res.data;
    setScores(mayScore(res.data));
    setOnTop(mayScore(res.data));
    setMine(res.data);
    if (!personId || noName) return;
    const kept = keptTask(tab()?.getItem(tapKey(slug)) ?? null, Date.now());
    tab()?.removeItem(tapKey(slug));
    if (kept && res.data.status !== "DECLINED" && res.data.offered.includes(kept) && !res.data.tasks.includes(kept)) {
      send({ ...res.data, status: "WAITING", tasks: [...res.data.tasks, kept] });
    }
  }, [slug, personId, noName, send]);

  React.useEffect(() => {
    if (!isLoading) void load();
  }, [isLoading, load]);

  const tap = (task: Task) => {
    if (!mine) return;
    if (!profile || noName) {
      tab()?.setItem(tapKey(slug), keepTask(task, Date.now()));
      if (profile) window.location.assign(welcomePath(here, locale));
      else setAsked(task);
      return;
    }
    const taking = mine.tasks.includes(task);
    if (taking && mine.approved_tasks.includes(task) && !window.confirm(t("confirmTakeBack"))) return;
    const tasks = toggled(mine.tasks, task);
    send({
      ...mine,
      tasks,
      approved_tasks: mine.approved_tasks.filter((x) => tasks.includes(x)),
      status: tasks.length === 0 ? "" : taking ? mine.status : "WAITING",
    });
  };

  const problemBox = problem && (
    <p role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
      {t(`problem.${problem}`)}{" "}
      {!mine && (
        <button type="button" onClick={() => void load()} className={cn("min-h-12 font-bold underline", RING)}>
          {t("tryAgain")}
        </button>
      )}
    </p>
  );

  const states = mine ? TASKS.map((task) => ({ task, state: taskState(task, mine) })) : [];
  // Something already offered stays on the page, also when no more people are needed for it.
  const shown = states.filter(({ task, state }) => state !== "free" || mine?.offered.includes(task));
  const waiting = states.some((s) => s.state === "asked");
  const approved = states.some((s) => s.state === "approved");
  const times = mine ? halfDays(mine.start_date, mine.days, locale) : [];
  const title = mine ? pickField(locale, mine, "title") : "";
  const declined = mine?.status === "DECLINED";

  return (
    <div className="max-w-xl space-y-5">
      <header className="space-y-1.5">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        {title && <p className="font-semibold text-muted-foreground">{title}</p>}
        {!declined && shown.length > 0 && <p className="text-[17px]">{t("lead")}</p>}
      </header>

      {problemBox}
      {!mine && !problem && <LoadingBox className="h-96 rounded-xl bg-secondary" />}

      {mine && declined && <p className={NOTHING_BOX}>{t("declined")}</p>}
      {mine && !declined && shown.length === 0 && <p className={NOTHING_BOX}>{t("closed")}</p>}

      {mine && !declined && shown.length > 0 && (
        <>
          {profile && scores && onTop && <MyScoringBox slug={slug} />}

          <ul className="space-y-2">
            {shown.map(({ task, state }) => (
              <li key={task}>
                {state === "free" ? (
                  <button
                    type="button"
                    onClick={() => tap(task)}
                    className={cn(ROW, RING, "border border-border bg-card hover:border-primary")}
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block text-[17px] font-bold leading-6">{t(`task.${task}`)}</span>
                      <span className="block text-base leading-6 text-muted-foreground">{t(`about.${task}`)}</span>
                    </span>
                    <Plus className="h-6 w-6 shrink-0 text-primary" aria-hidden="true" />
                  </button>
                ) : (
                  <div
                    className={cn(
                      ROW,
                      "border",
                      state === "notNeeded"
                        ? "border-border bg-secondary"
                        : "border-emerald-700 bg-emerald-50 dark:border-emerald-700 dark:bg-emerald-950/40",
                    )}
                  >
                    {state !== "notNeeded" && (
                      <Check
                        className="h-6 w-6 shrink-0 text-emerald-700 dark:text-emerald-300"
                        strokeWidth={3}
                        aria-hidden="true"
                      />
                    )}
                    <span className="min-w-0 flex-1">
                      <span className="block text-[17px] font-bold leading-6">{t(`task.${task}`)}</span>
                      <span className="block text-base leading-6">{t(`state.${state}`)}</span>
                    </span>
                    {state !== "notNeeded" && (
                      <button
                        type="button"
                        onClick={() => tap(task)}
                        aria-label={`${t("takeBack")}: ${t(`task.${task}`)}`}
                        className={cn(
                          "min-h-12 shrink-0 rounded-lg border border-border bg-card px-3 text-base font-semibold hover:border-primary",
                          RING,
                        )}
                      >
                        {t("takeBack")}
                      </button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>

          {profile && scores && !onTop && <MyScoringBox slug={slug} />}

          {asked && !profile && (
            <section
              aria-labelledby="volunteer-sign-in"
              ref={signInBox}
              className="space-y-3 rounded-[14px] bg-accent p-4.5"
            >
              <div role="status">
                <h2 id="volunteer-sign-in" className={SECTION_TITLE}>
                  {t("signInTitle")}
                </h2>
                <p>{t("signInText", { task: t(`task.${asked}`) })}</p>
              </div>
              <a
                href={signInHref("google", welcomePath(here, locale), locale)}
                className={cn(
                  "inline-flex min-h-13 w-full items-center justify-center gap-3 rounded-[10px] bg-primary px-4 text-[17px] font-bold text-primary-foreground hover:bg-primary-strong",
                  RING,
                )}
              >
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white">
                  <GoogleMark className="h-5 w-5" />
                </span>
                {t("google")}
              </a>
              <a
                href={signInHref("email", welcomePath(here, locale), locale)}
                className={cn("flex min-h-12 items-center justify-center rounded-lg font-semibold underline underline-offset-4", RING)}
              >
                {t("email")}
              </a>
            </section>
          )}

          {(waiting || approved) && (
            <section className="space-y-3">
              <p role="status" className="text-[17px] font-bold text-emerald-800 dark:text-emerald-300">
                {t(waiting ? "sent" : "inTeam")}
              </p>
              {mine.group_link && <TeamGroup slug={slug} link={mine.group_link} />}
              {mine.ask_parents && <p className="rounded-xl bg-secondary p-3.5">{t("group.parents")}</p>}
              {times.length > 0 && (
                <>
                  <h2 className={SECTION_TITLE}>{t("when")}</h2>
                  <div className="grid grid-cols-2 gap-2">
                    {times.map((h) => {
                      const on = mine.half_days.includes(h.key);
                      return (
                        <button
                          key={h.key}
                          type="button"
                          aria-pressed={on}
                          onClick={() => send({ ...mine, half_days: toggled(mine.half_days, h.key) })}
                          className={cn(
                            "inline-flex min-h-13 items-center justify-center gap-1.5 rounded-[10px] px-2 text-base font-bold",
                            RING,
                            on ? "border-2 border-primary bg-accent text-primary-strong" : "border border-border bg-card",
                          )}
                        >
                          {on && <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />}
                          {t(h.part, { day: h.day })}
                        </button>
                      );
                    })}
                  </div>
                  <p className="text-muted-foreground">{t("anyTime")}</p>
                </>
              )}
              {mine.plays.length > 0 && (
                <p className="flex gap-2.5 rounded-xl bg-secondary p-3.5">
                  <CalendarDays className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                  {t("plays", { games: mine.plays.map((g) => pickField(locale, g, "name")).join(", ") })}
                </p>
              )}
              <AlertsCard slug={slug} purpose={t(waiting ? "alertsWait" : "alertsTeam")} />
            </section>
          )}

          {mine.offered.length > 0 && (
            <section className="space-y-2 border-t border-border pt-5">
              <h2 className={SECTION_TITLE}>{t("shareTitle")}</h2>
              <ShareButton title={title} text={t("shareText")} path={`/events/${slug}/volunteer`} />
            </section>
          )}
        </>
      )}
      <TextLink href={`/events/${slug}`}>{t("back")}</TextLink>
    </div>
  );
}
