"use client";

import type { AccessList, EventAdminArea, PersonAccess, VolunteerPerson } from "@moc-community/api-client";
import { ArrowLeft, Check, ChevronRight, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Choice, Said } from "@/components/domain/control/bits";
import { SearchBox } from "@/components/domain/search-box";
import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { Switch } from "@/components/ui/switch";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { asksFirst, canSwitch, gamesOf, replaced, RIGHT_GROUPS, shownGroups, type RightName } from "@/lib/events/access";
import { fetchAccess, switchRight } from "@/lib/events/alerts-api";
import { dayAndTime } from "@/lib/events/event-home";
import { decideVolunteers, switchControls } from "@/lib/events/volunteer-api";
import { controlsFor, forApproveAll, toggled } from "@/lib/events/volunteers";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const AREAS: EventAdminArea[] = ["PEOPLE", "GAMES", "STAGE"];
const SMALL: readonly string[] = RIGHT_GROUPS[1].rights;

interface Props {
  slug: string;
  /** Somebody leaves this panel for another page. */
  onGo?: () => void;
  /** Only so many people, with the way to all of them. */
  most?: number;
  /** When these people can come and what they play, if the page knows it. */
  offers?: readonly VolunteerPerson[];
  aboutOffer?: (offer: VolunteerPerson) => string;
  /** Something changed: the page may know more that depends on it. */
  onChanged?: () => void;
  /** Shown below the lists, not beside one person. */
  children?: React.ReactNode;
}

/** Find a person, and give or take each role with one tap (specs 056 and 060). Site admins see every
 * role, event admins those of volunteers: the server says which, and refuses the others. */
export function AccessPanel({ slug, onGo, most, offers, aboutOffer, onChanged, children }: Props) {
  const t = useTranslations("alerts.access");
  const tControl = useTranslations("volunteers");
  const tRole = useTranslations("people.roles");
  const tArea = useTranslations("eventAdmins.area");
  const tTask = useTranslations("volunteer.task");
  const locale = useLocale();
  const [text, setText] = React.useState("");
  const [data, setData] = React.useState<AccessList | null>(null);
  const [person, setPerson] = React.useState<PersonAccess | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [said, setSaid] = React.useState<{ text: string; undo: string[] } | null>(null);
  const [busy, setBusy] = React.useState(false);
  const wanted = text.trim();
  const searching = wanted.length >= 2;

  const fail = React.useCallback(
    (res: { status: number; errorBody?: Record<string, unknown> | null }) => {
      const code = String(res.errorBody?.code ?? "");
      setProblem(res.status === 0 ? "offline" : t.has(`problem.${code}`) ? code : res.status === 403 || res.status === 401 ? "denied" : "failed");
    },
    [t],
  );

  const latest = React.useRef(0);
  const load = React.useCallback(async () => {
    const turn = ++latest.current;
    const res = await orOffline(fetchAccess(slug, searching ? wanted : ""));
    if (turn !== latest.current) return; // The person typed on.
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
    } else fail(res);
  }, [slug, searching, wanted, fail]);

  React.useEffect(() => {
    const timer = setTimeout(() => void load(), searching ? 300 : 0);
    return () => clearTimeout(timer);
  }, [load, searching]);

  const nameOf = (p: PersonAccess) => pickField(locale, p, "name");
  const rightName = (right: string) => (SMALL.includes(right) ? tControl(`control.${right}`) : tRole(`${right}.name`));
  const rightAbout = (right: RightName) =>
    SMALL.includes(right) ? tControl(`controlAbout.${right}`) : t(`about.${right as "ADMIN"}`);
  const has = (p: PersonAccess, right: string) => p.rights.find((r) => r.right === right);

  const isOwner = Boolean(data?.may_give.includes("ADMIN"));
  const judged = data?.games ?? [];
  const allGames = judged.map((g) => g.id);

  const change = async (p: PersonAccess, right: RightName, on: boolean, more: { area?: string; games?: string[] } = {}) => {
    if (asksFirst(right, on) && !window.confirm(t(`sure.${right as "ADMIN"}`, { name: nameOf(p) }))) return;
    setBusy(true);
    setSaid(null);
    const res = await orOffline(switchRight(slug, p.id, { right, on, area: (more.area ?? "") as EventAdminArea, games: more.games ?? [] }));
    setBusy(false);
    if (!res.ok || !res.data) return fail(res);
    const next = res.data;
    setProblem(null);
    setPerson(next);
    setData((old) => old && { ...old, waiting: replaced(old.waiting, next), people: replaced(old.people, next) });
    onChanged?.();
  };

  const answer = async (p: PersonAccess, yes: boolean) => {
    if (!p.request_id) return;
    setBusy(true);
    const on = controlsFor(p.wants);
    const res = await orOffline(
      yes && on.length
        ? switchControls(slug, { id: p.request_id, on, off: [] })
        : decideVolunteers(slug, [p.request_id], yes ? "APPROVE" : "DECLINE"),
    );
    setBusy(false);
    if (!res.ok) return fail(res);
    setSaid({ text: t(yes ? "approved" : "declined", { name: nameOf(p) }), undo: [p.request_id] });
    setPerson(null);
    void load();
    onChanged?.();
  };

  const decide = async (ids: string[], decision: "APPROVE" | "DECLINE" | "UNDO", text = "") => {
    setBusy(true);
    const res = await orOffline(decideVolunteers(slug, ids, decision));
    setBusy(false);
    if (!res.ok) return fail(res);
    setSaid(text ? { text, undo: ids } : null);
    setPerson(null);
    void load();
    onChanged?.();
  };

  // "Approve all" leaves out who is under 18, and gives no role by itself.
  const together = forApproveAll(offers ?? []).filter((o) => data?.waiting.some((p) => p.request_id === o.id));

  const trouble = problem && (
    <p role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}
    </p>
  );

  if (person) {
    const offer = offers?.find((o) => o.id === person.request_id);
    const waits = person.wants.length > 0;
    const others = person.others.map((r) => tRole(`${r}.name`));
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={() => {
            setPerson(null);
            setProblem(null);
            void load();
          }}
          className="-ml-1 inline-flex min-h-12 items-center gap-2 font-semibold hover:text-primary"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("back")}
        </button>
        <div>
          <h3 className="break-words font-heading text-[22px] font-bold leading-7">{nameOf(person)}</h3>
          <p className="text-muted-foreground">
            {[pickField(locale, person, "village_unit"), person.is_me ? t("you") : ""].filter(Boolean).join(" · ")}
          </p>
          {person.under_18 && <p className="font-semibold text-amber-900 dark:text-amber-200">{t("under18")}</p>}
          {offer && aboutOffer && <p>{aboutOffer(offer)}</p>}
        </div>
        {trouble}
        {waits && (
          <div className="space-y-3 rounded-xl border-2 border-foreground p-3.5">
            <p className="font-semibold">{t("wants", { what: person.wants.map((w) => tTask(w)).join(", ") })}</p>
            <div className="grid grid-cols-2 gap-2">
              <button type="button" disabled={busy} onClick={() => void answer(person, true)} className={cn(BUTTON, DARK)}>
                <Check className="h-5 w-5" aria-hidden="true" />
                {t("approve")}
              </button>
              <button type="button" disabled={busy} onClick={() => void answer(person, false)} className={cn(BUTTON, LINE)}>
                <X className="h-5 w-5" aria-hidden="true" />
                {t("decline")}
              </button>
            </div>
          </div>
        )}
        {shownGroups(data?.may_give ?? [], judged.length).map((group) => (
          <section key={group.name}>
            <h4 className="text-[17px] font-bold">{t(`group.${group.name}`)}</h4>
            <ul className="divide-y divide-border">
              {group.rights.map((right) => {
                const found = has(person, right);
                const locked = busy || !canSwitch(right, person.is_me, found, isOwner);
                const words = (
                  <span className="min-w-0">
                    <span className="block break-words text-[17px] font-semibold leading-6">{rightName(right)}</span>
                    <span className="block break-words text-muted-foreground">{rightAbout(right)}</span>
                    {found?.lasting && group.name === "small" && <span className="block font-semibold">{t("allEvents")}</span>}
                    {found?.begins_at && <span className="block font-semibold">{t("begins", { time: dayAndTime(locale, found.begins_at) })}</span>}
                  </span>
                );
                if (right === "JUDGE") {
                  const now = gamesOf(found, allGames);
                  return (
                    <li key={right} className="space-y-2 py-2.5">
                      {words}
                      <div role="group" aria-label={`${rightName(right)}: ${nameOf(person)}`} className="flex flex-wrap gap-2">
                        {judged.map((g) => (
                          <button
                            key={g.id}
                            type="button"
                            disabled={locked}
                            aria-pressed={now.includes(g.id)}
                            onClick={() => {
                              const games = toggled(now, g.id);
                              void change(person, right, games.length > 0, { games });
                            }}
                            className={cn(BUTTON, "min-h-12 px-3 text-base", now.includes(g.id) ? "border border-foreground bg-foreground text-background" : LINE)}
                          >
                            {now.includes(g.id) && <Check className="h-4 w-4 shrink-0" strokeWidth={3} aria-hidden="true" />}
                            {pickField(locale, g, "name")}
                          </button>
                        ))}
                      </div>
                    </li>
                  );
                }
                return (
                  <li key={right}>
                    <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3 py-2.5">
                      {words}
                      <Switch
                        checked={Boolean(found)}
                        disabled={locked}
                        onCheckedChange={(on) => void change(person, right, on)}
                        aria-label={`${rightName(right)}: ${nameOf(person)}`}
                      />
                    </label>
                    {right === "EVENT_ADMIN" && found && (
                      <div className="pb-3">
                        <p className="pb-2 text-muted-foreground">{t("firstFor")}</p>
                        <Choice
                          label={t("firstFor")}
                          columns={1}
                          value={found.area as EventAdminArea}
                          onPick={(area) => {
                            if (!busy && area !== found.area) void change(person, right, true, { area });
                          }}
                          options={AREAS.map((a) => ({ value: a, text: tArea(a) }))}
                        />
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
        {others.length > 0 && <p>{t("also", { what: others.join(", ") })}</p>}
        {person.in_team && person.request_id && !person.is_me && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (window.confirm(t("sureLeave", { name: nameOf(person) }))) {
                void decide([String(person.request_id)], "DECLINE", t("left", { name: nameOf(person) }));
              }
            }}
            className={cn(BUTTON, LINE, "w-full")}
          >
            {t("leave")}
          </button>
        )}
        {isOwner && (
          <Link href={`/work/people?member=${person.id}`} onClick={onGo} className={cn(BUTTON, LINE, "w-full")}>
            {t("more")}
          </Link>
        )}
      </div>
    );
  }

  const rows = (people: readonly PersonAccess[], asking = false) => (
    <ul className="space-y-2">
      {people.map((p) => {
        const about = asking
          ? p.wants.map((w) => tTask(w)).join(", ")
          : [...p.rights.map((r) => rightName(r.right)), ...p.others.map((r) => tRole(`${r}.name`))].join(", ") || (p.in_team ? t("inTeam") : "");
        return (
          <li key={p.id}>
            <button
              type="button"
              onClick={() => {
                setSaid(null);
                setPerson(p);
              }}
              className="flex min-h-16 w-full items-center gap-2 rounded-xl border border-border bg-background p-3.5 text-left hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="min-w-0 flex-1">
                <strong className="block break-words text-[17px] leading-6">{nameOf(p)}</strong>
                {/* The village tells two people with one name apart. */}
                <span className="block break-words text-muted-foreground">
                  {[pickField(locale, p, "village_unit"), about || t("noRights")].filter(Boolean).join(" · ")}
                </span>
              </span>
              <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
            </button>
          </li>
        );
      })}
    </ul>
  );

  return (
    <div className="space-y-4">
      <SearchBox label={t("search")} value={text} onChange={setText} />
      {said && <Said text={said.text} onUndo={said.undo.length ? () => void decide(said.undo, "UNDO") : undefined} />}
      {trouble}
      {!data && !problem && <LoadingBox className="h-40 rounded-xl bg-secondary" />}
      {data && data.waiting.length > 0 && (
        <section className="space-y-2">
          <h3 className="text-[17px] font-bold">{t("waiting", { count: data.waiting.length })}</h3>
          {rows(data.waiting.slice(0, most), true)}
          {!most && together.length > 1 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void decide(together.map((o) => o.id), "APPROVE", t("approvedMany", { count: together.length }))}
              className={cn(BUTTON, LINE, "w-full")}
            >
              {t("approveAll", { count: together.length })}
            </button>
          )}
        </section>
      )}
      {data && (searching || data.people.length > 0) && (
        <section className="space-y-2">
          {!searching && <h3 className="text-[17px] font-bold">{t("have")}</h3>}
          {rows(searching ? data.people : data.people.slice(0, most))}
          {searching && data.people.length === 0 && <p className="rounded-xl bg-secondary p-4">{t("nobody")}</p>}
        </section>
      )}
      {!searching && children}
    </div>
  );
}
