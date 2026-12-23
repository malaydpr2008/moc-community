"use client";

import type { GiveTask, VolunteerDecision, VolunteerList, VolunteerPerson } from "@moc-community/api-client";
import { ArrowLeft, Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AlertsCard } from "@/components/domain/live/my-event";
import { ShareButton } from "@/components/domain/ShareButton";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { TaskForm, upperFirst } from "@/components/domain/volunteers/task-form";
import { ControlSwitches } from "@/components/domain/volunteers/control-switches";
import { GroupLink } from "@/components/domain/volunteers/group-link";
import { Switch } from "@/components/ui/switch";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  decideVolunteers,
  fetchVolunteers,
  giveVolunteerTask,
  setVolunteerGroup,
  setVolunteerTasksOff,
  switchControls,
  takeVolunteerTask,
} from "@/lib/events/volunteer-api";
import {
  canSeeGroup,
  controlsFor,
  forApproveAll,
  halfDays,
  TASKS,
  toggled,
  withControl,
  type ControlName,
} from "@/lib/events/volunteers";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const BUTTON =
  "inline-flex min-h-13 items-center justify-center gap-2 rounded-[10px] px-4 text-[17px] font-bold disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const LINE = "border border-border bg-card hover:border-primary";
const DARK = "bg-foreground text-background hover:opacity-90";

const KNOWN = ["not_yourself", "event_needs_date", "time_over", "only_owner"] as const;
type Problem = "offline" | "denied" | "failed" | (typeof KNOWN)[number];

/** The organizer's request list: approve one or all, and undo (spec 051, story 2). */
export function VolunteerRequests({ slug }: { slug: string }) {
  const t = useTranslations("volunteers");
  const tTask = useTranslations("volunteer");
  const locale = useLocale();
  const [data, setData] = React.useState<VolunteerList | null>(null);
  const [problem, setProblem] = React.useState<Problem | null>(null);
  const [busy, setBusy] = React.useState(false);
  // `task` with an id: Undo takes only that task back. Without ids there is nothing to undo.
  const [done, setDone] = React.useState<{ text: string; ids: string[]; task?: string } | null>(null);
  // Whose switches or judge form are open; while somebody still waits, the switches chosen so far.
  const [open, setOpen] = React.useState<{ id: string; view: "controls" | "judge"; on: ControlName[] } | null>(null);

  const take = React.useCallback((res: Awaited<ReturnType<typeof fetchVolunteers>> | { ok: false; status: number; data: null }) => {
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
      return true;
    }
    const code = String(("errorBody" in res && res.errorBody?.code) || "");
    const known = KNOWN.find((x) => x === code);
    setProblem(known ?? (res.status === 0 ? "offline" : res.status === 403 || res.status === 401 ? "denied" : "failed"));
    return false;
  }, []);

  const load = React.useCallback(async () => {
    take(await orOffline(fetchVolunteers(slug)));
  }, [slug, take]);

  React.useEffect(() => {
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
  }, [load]);

  const nameOf = (p: VolunteerPerson) => pickField(locale, p, "name");

  const decide = async (people: VolunteerPerson[], decision: Exclude<VolunteerDecision, "UNDO">) => {
    setBusy(true);
    const ids = people.map((p) => p.id);
    // Only the organizer can take somebody out of the WhatsApp group.
    const inGroup = decision === "DECLINE" && Boolean(data?.group_link) && people.some(canSeeGroup);
    const ok = take(await orOffline(decideVolunteers(slug, ids, decision)));
    setBusy(false);
    if (!ok) return;
    setDone({
      ids,
      text: [
        people.length > 1
          ? t("approvedMany", { count: people.length })
          : t(decision === "APPROVE" ? "approvedOne" : "declinedOne", { name: nameOf(people[0]) }),
        inGroup ? t("group.takeOut") : "",
      ]
        .filter(Boolean)
        .join(" "),
    });
  };

  const undo = async () => {
    if (!done) return;
    setBusy(true);
    const ok = take(await orOffline(done.task ? takeVolunteerTask(slug, done.task) : decideVolunteers(slug, done.ids, "UNDO")));
    setBusy(false);
    if (ok) setDone(null);
  };

  const give = async (p: VolunteerPerson, task: Omit<GiveTask, "id">, text: string) => {
    setBusy(true);
    const before = new Set(p.given.map((g) => g.id));
    const res = await orOffline(giveVolunteerTask(slug, { id: p.id, ...task }));
    const ok = take(res);
    setBusy(false);
    if (!ok || !res.data) return;
    const given = res.data.people.find((x) => x.id === p.id)?.given.find((g) => !before.has(g.id));
    setOpen(null);
    // Approved a moment ago: Undo takes back both. Already in the team: only the new task.
    setDone({ text, ids: p.status === "WAITING" ? [p.id] : [], task: p.status === "WAITING" ? undefined : given?.id });
    window.scrollTo({ top: 0 });
  };

  /** In the team a switch counts at once; somebody who waits is approved with the chosen ones. */
  const change = async (p: VolunteerPerson, on: ControlName[], off: ControlName[] = []) => {
    setBusy(true);
    const ok = take(await orOffline(switchControls(slug, { id: p.id, on, off })));
    setBusy(false);
    if (!ok || p.status !== "WAITING") return;
    setOpen(null);
    setDone({
      ids: [p.id],
      text: t("approvedWith", { name: nameOf(p), list: on.map((c) => t(`control.${c}`)).join(", ") }),
    });
    window.scrollTo({ top: 0 });
  };

  const takeBack = async (p: VolunteerPerson, taskId: string) => {
    setBusy(true);
    const ok = take(await orOffline(takeVolunteerTask(slug, taskId)));
    setBusy(false);
    if (ok) setDone({ text: t("taskTaken", { name: nameOf(p) }), ids: [] });
  };

  const onOf = (p: VolunteerPerson): ControlName[] => p.controls.map((c) => c.control);
  // Scoring and website help open nothing by themselves, so there is nothing to choose.
  const needsSwitch = (p: VolunteerPerson) => controlsFor(p.tasks).length > 0;
  const approveText = (p: VolunteerPerson) => (needsSwitch(p) && open?.id !== p.id ? "approveChoose" : "approve");

  const people = data?.people ?? [];
  const waiting = people.filter((p) => p.status === "WAITING");
  const team = people.filter((p) => p.status === "APPROVED");
  const declined = people.filter((p) => p.status === "DECLINED");
  const all = forApproveAll(people);
  const times = data ? halfDays(data.start_date, data.days, locale) : [];
  const title = data ? pickField(locale, data, "title") : "";

  const whenOf = (halfDay: string) => {
    const found = times.find((h) => h.key === halfDay);
    return found ? tTask(found.part, { day: found.day }) : t("allDays");
  };

  const free = (p: VolunteerPerson) => {
    const chosen = times.filter((h) => p.half_days.includes(h.key));
    return chosen.length === 0 || chosen.length === times.length
      ? t("anyTime")
      : t("free", { times: chosen.map((h) => tTask(h.part, { day: h.day })).join(", ") });
  };

  const about = (p: VolunteerPerson, tasks: readonly VolunteerPerson["tasks"][number][]) => (
    <>
      <div>
        <h3 className="break-words text-lg font-bold leading-6">{nameOf(p)}</h3>
        {pickField(locale, p, "village_unit") && (
          <p className="break-words text-muted-foreground">{pickField(locale, p, "village_unit")}</p>
        )}
      </div>
      <ul className="flex flex-wrap gap-1.5">
        {tasks.map((task) => (
          <li key={task} className="rounded-full bg-accent px-3 py-1 text-base font-semibold text-accent-foreground">
            {tTask(`task.${task}`)}
          </li>
        ))}
      </ul>
      <p>
        {free(p)}
        {p.plays.length > 0 && (
          <span className="block">
            {t("plays", { games: p.plays.map((g) => pickField(locale, g, "name")).join(", ") })}
          </span>
        )}
      </p>
      {(p.under_18 || !p.age_known) && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 font-semibold text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
          {t(p.under_18 ? "under18" : "ageUnknown")}
        </p>
      )}
    </>
  );

  const CARD = "space-y-3 rounded-[14px] border border-border bg-card p-3.5";

  return (
    <div className="mx-auto max-w-3xl space-y-5 pb-10">
      <Link
        href={data?.manages ? `/work/events/${slug}` : `/work/events/${slug}/control`}
        className="desk-back inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        {t(data?.manages ? "back" : "backControl")}
      </Link>
      <header>
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        <p className="text-muted-foreground">{title}</p>
      </header>

      {problem && (
        <p role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-3.5 font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
          {t(`problem.${problem}`)}{" "}
          {problem !== "denied" && (
            <button type="button" onClick={() => void load()} className="min-h-12 font-bold underline">
              {t("tryAgain")}
            </button>
          )}
        </p>
      )}
      {!data && !problem && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {data && problem !== "denied" && (
        <>
          <section className="space-y-3">
            <div className="flex min-h-13 flex-wrap items-center justify-between gap-2">
              <h2 className="font-heading text-xl font-bold">{t("waiting", { count: waiting.length })}</h2>
              {all.length > 1 && (
                <button type="button" disabled={busy} onClick={() => void decide(all, "APPROVE")} className={cn(BUTTON, DARK)}>
                  {t("approveAll", { count: all.length })}
                </button>
              )}
            </div>
            {done && (
              <div
                role="status"
                className="flex items-center gap-2.5 rounded-xl bg-emerald-50 p-3 font-bold text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100"
              >
                <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
                <span className="min-w-0 flex-1 break-words">{done.text}</span>
                {(done.ids.length > 0 || done.task) && (
                  <button type="button" disabled={busy} onClick={() => void undo()} className={cn(BUTTON, LINE, "min-h-12 text-foreground")}>
                    {t("undo")}
                  </button>
                )}
              </div>
            )}
            {waiting.length === 0 ? (
              <p className="rounded-xl bg-secondary p-5">{t(people.length ? "nobodyWaits" : "nobodyYet")}</p>
            ) : (
              <ul className="space-y-3">
                {waiting.map((p) => (
                  <li key={p.id} className={CARD}>
                    {about(p, p.tasks.filter((x) => !p.approved_tasks.includes(x)))}
                    {p.approved_tasks.length > 0 && (
                      <p className="text-muted-foreground">
                        {t("alreadyIn", { tasks: p.approved_tasks.map((x) => tTask(`task.${x}`)).join(", ") })}
                      </p>
                    )}
                    {!p.is_me && open?.id === p.id && (
                      <ControlSwitches
                        person={p}
                        name={nameOf(p)}
                        on={open.on}
                        isOwner={data.is_owner}
                        lasting={data.lasting}
                        busy={busy}
                        onSwitch={(c, value) => setOpen({ ...open, on: withControl(open.on, c, value) })}
                      />
                    )}
                    {!p.is_me && (
                      <button
                        type="button"
                        disabled={busy}
                        aria-label={`${t(approveText(p))}: ${nameOf(p)}`}
                        onClick={() => {
                          if (!needsSwitch(p)) void decide([p], "APPROVE");
                          else if (open?.id !== p.id) setOpen({ id: p.id, view: "controls", on: [...new Set([...onOf(p), ...controlsFor(p.tasks)])] });
                          else {
                            const off = onOf(p).filter((c) => !open.on.includes(c));
                            if (open.on.length || off.length) void change(p, open.on.filter((c) => !onOf(p).includes(c)), off);
                            else void decide([p], "APPROVE");
                          }
                        }}
                        className={cn(BUTTON, "w-full bg-primary text-primary-foreground hover:bg-primary-strong")}
                      >
                        <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
                        {t(approveText(p))}
                      </button>
                    )}
                    {p.tasks.includes("SCORER") && <p className="text-muted-foreground">{t("scorerNext")}</p>}
                    <div className={cn("grid gap-2", (p.is_me || needsSwitch(p)) && "grid-cols-2")}>
                      {(p.is_me || needsSwitch(p)) && (
                        <button
                          type="button"
                          disabled={busy}
                          aria-label={`${t("onlyApprove")}: ${nameOf(p)}`}
                          onClick={() => void decide([p], "APPROVE")}
                          className={cn(BUTTON, LINE)}
                        >
                          {t("onlyApprove")}
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={busy}
                        aria-label={`${t("no")}: ${nameOf(p)}`}
                        onClick={() => void decide([p], "DECLINE")}
                        className={cn(BUTTON, LINE)}
                      >
                        {t("no")}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {waiting.length > 0 && <p className="text-muted-foreground">{t("hint")}</p>}
          </section>

          <AlertsCard slug={slug} purpose={t("alerts")} />

          {data.manages && <GroupLink
            link={data.group_link}
            count={people.filter(canSeeGroup).length}
            busy={busy}
            onSave={async (link) => {
              setBusy(true);
              const ok = take(await orOffline(setVolunteerGroup(slug, link)));
              setBusy(false);
              return ok;
            }}
          />}

          {team.length > 0 && (
            <section className="space-y-3">
              <h2 className="font-heading text-xl font-bold">{t("team", { count: team.length })}</h2>
              <p className="text-muted-foreground">{t("teamHint")}</p>
              <ul className="space-y-3">
                {team.map((p) => (
                  <li key={p.id} className={CARD}>
                    {about(p, p.approved_tasks)}
                    {p.given.map((g) => (
                      <div key={g.id} className="flex items-center gap-3 rounded-xl bg-secondary p-3">
                        <span className="min-w-0 flex-1 break-words">
                          <strong className="block">{upperFirst(t(`role.${g.role}`))}</strong>
                          {[pickField(locale, g, "place") || t("wholeEvent"), whenOf(g.half_day)].join(", ")}
                        </span>
                        <button
                          type="button"
                          disabled={busy}
                          aria-label={`${t("takeBack")}: ${nameOf(p)}, ${t(`role.${g.role}`)}`}
                          onClick={() => void takeBack(p, g.id)}
                          className={cn(BUTTON, LINE, "min-h-12 shrink-0 text-base")}
                        >
                          {t("takeBack")}
                        </button>
                      </div>
                    ))}
                    {onOf(p).length > 0 && !(open?.id === p.id && open.view === "controls") && (
                      <p className="rounded-xl bg-secondary p-3">
                        <strong className="block">{t("may")}</strong>
                        {onOf(p).filter((c) => c !== "JOURNALIST" || !onOf(p).includes("TRUSTED_WRITER")).map((c) => t(`control.${c}`)).join(", ")}
                      </p>
                    )}
                    {!p.is_me && open?.id === p.id && open.view === "controls" && (
                      <ControlSwitches
                        person={p}
                        name={nameOf(p)}
                        on={onOf(p)}
                        isOwner={data.is_owner}
                        lasting={data.lasting}
                        busy={busy}
                        onSwitch={(c, value) => void change(p, value ? [c] : [], value ? [] : [c])}
                      />
                    )}
                    {!p.is_me && open?.id === p.id && open.view === "judge" && (
                      <TaskForm person={p} data={data} busy={busy} onGive={(task, text) => void give(p, task, text)} />
                    )}
                    <div className="grid grid-cols-[1.35fr_1fr] gap-2">
                    {!p.is_me &&
                      (["controls", "judge"] as const).map((view) => {
                        const shown = open?.id === p.id && open.view === view;
                        const text = t(shown ? "close" : view === "controls" ? "controls" : "judge");
                        return (
                          <button
                            key={view}
                            type="button"
                            disabled={busy}
                            aria-expanded={shown}
                            aria-label={`${text}: ${nameOf(p)}`}
                            onClick={() => setOpen(shown ? null : { id: p.id, view, on: [] })}
                            className={cn(BUTTON, view === "controls" ? DARK : LINE, "min-h-12 px-2 text-base")}
                          >
                            {text}
                          </button>
                        );
                      })}
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={`${t("remove")}: ${nameOf(p)}`}
                      onClick={() => {
                        if (window.confirm(t("confirmRemove", { name: nameOf(p) }))) void decide([p], "DECLINE");
                      }}
                      className={cn(BUTTON, LINE, "col-span-2 min-h-12 text-base")}
                    >
                      {t("remove")}
                    </button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {declined.length > 0 && (
            <details>
              <summary className="min-h-12 cursor-pointer py-3 text-[17px] font-bold">
                {t("declined", { count: declined.length })}
              </summary>
              <ul className="space-y-3">
                {declined.map((p) => (
                  <li key={p.id} className={CARD}>
                    {about(p, p.tasks)}
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={`${t("approveAfterAll")}: ${nameOf(p)}`}
                      onClick={() => void decide([p], "APPROVE")}
                      className={cn(BUTTON, LINE, "min-h-12 text-base")}
                    >
                      {t("approveAfterAll")}
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          )}

          <section className="space-y-2 border-t border-border pt-5">
            <h2 className={SECTION_TITLE}>{t("shareTitle")}</h2>
            <p className="text-muted-foreground">{t("shareHint")}</p>
            <ShareButton title={title} text={tTask("shareText")} path={`/events/${slug}/volunteer`} />
          </section>

          {data.manages && <details className="border-t border-border pt-2">
            <summary className="min-h-12 cursor-pointer py-3 text-[17px] font-bold">{t("tasksTitle")}</summary>
            <p className="text-muted-foreground">{t("tasksHint")}</p>
            <ul className="divide-y divide-border">
              {TASKS.map((task) => (
                <li key={task}>
                  <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3 py-2">
                    <span className="text-[17px]">{tTask(`task.${task}`)}</span>
                    <Switch
                      checked={!data.tasks_off.includes(task)}
                      disabled={busy}
                      onCheckedChange={async () => {
                        setBusy(true);
                        take(await orOffline(setVolunteerTasksOff(slug, toggled(data.tasks_off, task))));
                        setBusy(false);
                      }}
                    />
                  </label>
                </li>
              ))}
            </ul>
          </details>}
        </>
      )}
    </div>
  );
}
