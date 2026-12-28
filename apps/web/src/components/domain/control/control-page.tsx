"use client";

import { CalendarDays, Check, ChevronDown, ChevronRight, Clock, Images, ListChecks, Megaphone, Newspaper, Pencil, Play, Trophy, UserCog, UsersRound } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AccessPanel } from "@/components/domain/alerts/access-panel";
import { useAuth } from "@/components/domain/auth-provider";
import { CARD, Choice, H2, Head, ItemActions, NeedCard, PlaceCard, ReadyPart, SOFT, Tag, useNames } from "@/components/domain/control/bits";
import { DeskSaid, DeskView, useDesk } from "@/components/domain/control/desk-view";
import { ControlNotes, LastActions } from "@/components/domain/control/notes";
import { useView } from "@/components/domain/control/use-view";
import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, DARK, LINE, useSignedIn } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { daysUntil, findItem, needsFor, startsSoon, type NeedTab } from "@/lib/control";
import { deskHref } from "@/lib/event-desk";
import { todayIso } from "@/lib/events/dates";
import { bigDate } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** One page for everything that happens at the event (spec 046), for the owner, the event admins
 * and helpers with a task. Each sees only what they may do. */
export function ControlPage({ slug }: { slug: string }) {
  const t = useTranslations("control");
  const tFront = useTranslations("coverage.choose");
  const locale = useLocale();
  const names = useNames();
  const { session } = useAuth();
  const ready = useSignedIn(`/work/events/${slug}/control`);
  const view = useView();
  const desk = useDesk(slug, ready, view, () => {
    // Whoever works through the list of matches stays in it.
    if (view.name !== "matches") view.close();
  });
  const { control, act, last, setLast, trouble, leads } = desk;
  const [tab, setTab] = React.useState<NeedTab | "places" | null>(null);
  const { board, now } = control;

  if (!board) {
    return (
      <div className="mx-auto max-w-3xl space-y-4 pb-10">
        <Head title={t("title")} />
        <ControlNotes control={control} />
        {!control.problem && <LoadingBox className="h-72 rounded-xl bg-secondary" />}
      </div>
    );
  }

  const { rights, places } = board;
  const before = board.event_phase === "before";
  const me = session.profile ? pickField(locale, session.profile, "full_name") : "";
  const role = rights.manages ? "" : rights.phase ? t("eventAdmin") : t("helper");
  if (view.name) {
    const nextLook = cn(BUTTON, LINE, "w-full");
    return (
      <div className="mx-auto max-w-3xl space-y-4 pb-10">
        <DeskView
          slug={slug}
          desk={desk}
          view={view}
          sub={[me, role].filter(Boolean).join(", ")}
          back={view.name === "change" ? () => view.swap("matches") : view.close}
          backFromScorer={() => window.history.back()}
          nextMatches={
            board.practice ? (
              <button type="button" onClick={() => view.swap("matches")} className={nextLook}>
                {t("scorer.nextMatches")}
              </button>
            ) : (
              <Link href={`/events/${slug}/schedule?scorer=${board.scoring.waiting ? "asked" : "free"}`} className={nextLook}>
                {t("scorer.nextMatches")}
              </Link>
            )
          }
        />
        <ControlNotes control={control} />
      </div>
    );
  }

  // The job of a volunteer ends with the result; the score page is not theirs any more.
  const confirmed = board.actions.some((a) => (a.kind === "RESULT" || a.kind === "PODIUM") && !a.undone);
  const waiting = needsFor(board, "all");
  const mine = needsFor(board, "mine");
  const shownTab = tab ?? (before ? "all" : !leads ? "places" : rights.area && mine.length ? "mine" : "all");
  const needs = shownTab === "mine" ? mine : waiting;
  // Matches are the area "Games"; the others see them under "All".
  const soon =
    rights.start && !before && leads && shownTab !== "places" && (shownTab === "all" || rights.area === "GAMES")
      ? startsSoon(board, now, rights.people)
      : [];
  const days = daysUntil(board.start_date, todayIso());
  const opens = bigDate(locale, board.start_date, board.start_date);
  const tabs = [
    ...(rights.area ? [{ value: "mine" as const, text: t("tab.mine", { count: mine.length }) }] : []),
    { value: "all" as const, text: t(rights.area ? "tab.all" : "tab.needs", { count: waiting.length }) },
    ...(rights.start || !before ? [{ value: "places" as const, text: t("tab.places") }] : []),
  ];
  const link = (view_: string, text: string, icon: React.ReactNode, dark = false) => (
    <button type="button" onClick={() => view.open(view_)} className={cn(BUTTON, dark ? DARK : LINE, "min-h-15 px-2 leading-5")}>
      {icon}
      {text}
    </button>
  );
  const page_ = (href: string, text: string, icon: React.ReactNode) => (
    <Link href={href} className={cn(BUTTON, LINE, "min-h-15 px-2 leading-5")}>
      {icon}
      {text}
    </Link>
  );
  const icon = "h-5 w-5 shrink-0";

  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-10">
      <Head
        title={t(before ? "preparation" : board.event_phase === "during" ? "today" : "title")}
        sub={[me, role].filter(Boolean).join(", ") || pickField(locale, board, "title")}
      >
        {board.practice && <Tag>{t("practice")}</Tag>}
      </Head>
      <ControlNotes control={control} trouble={trouble} />
      <DeskSaid desk={desk} />
      {before && days !== null && days > 0 && (
        <p className="font-heading text-[25px] font-bold leading-8">{t("daysLeft", { count: days })}</p>
      )}

      {before && rights.people && (
        <section className="space-y-3">
          <h2 className={H2}>{t("giveRole")}</h2>
          <AccessPanel slug={slug} most={4} onChanged={() => void control.reload()}>
            <Link href={`/work/events/${slug}/roles`} className={cn(BUTTON, LINE, "w-full")}>
              <UserCog className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("allRoles")}
            </Link>
          </AccessPanel>
        </section>
      )}

      {leads && rights.start && !before && (
        <>
          <button type="button" onClick={() => view.open("matches")} className={cn(BUTTON, DARK, "min-h-15 w-full justify-start text-left")}>
            <ListChecks className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span className="min-w-0 flex-1">{t("matches.open")}</span>
            <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
          </button>
          {board.missing > 0 && (
            <button
              type="button"
              onClick={() => view.open("matches/missing")}
              className="min-h-12 text-left font-semibold text-primary underline underline-offset-4"
            >
              {t("matches.missing", { count: board.missing })}
            </button>
          )}
        </>
      )}

      {leads && tabs.length > 1 && (
        <Choice label={t("tab.label")} columns={tabs.length as 2 | 3} value={shownTab} onPick={setTab} options={tabs} />
      )}

      {shownTab === "places" ? (
        <ul className="grid gap-3 sm:grid-cols-2">
          {places.map((p) => (
            <PlaceCard key={p.key} place={p} may={rights.start} leads={leads} act={act} />
          ))}
          {places.length === 0 && (leads ? <li className={SOFT}>{t("noPlaces")}</li> : <li className={cn(SOFT, "space-y-3 sm:col-span-2")}>
            <p className="font-heading text-xl font-bold">{t(confirmed ? "scorer.done" : "scorer.noMatch")}</p>
            <Link href={board.practice ? `/events/${slug}/volunteer` : `/events/${slug}/schedule?scorer=free`} className={cn(BUTTON, LINE, "w-full")}>
              {t("scorer.moreMatches")}
            </Link>
          </li>)}
        </ul>
      ) : needs.length > 0 ? (
        <ul className="grid gap-3 sm:grid-cols-2">
          {needs.map((n) => {
            const at = n.item_id ? findItem(places, n.item_id) : null;
            return (
              <NeedCard
                key={n.key}
                need={n}
                slug={slug}
                place={at?.place ?? places.find((p) => p.key === n.place) ?? null}
                item={at?.item ?? null}
                now={now}
                may={rights.start}
                act={act}
              />
            );
          })}
        </ul>
      ) : soon.length > 0 ? null : (
        <div className="flex items-center gap-3 rounded-xl bg-emerald-50 p-4 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100">
          <Check className="h-7 w-7 shrink-0" strokeWidth={3} aria-hidden="true" />
          <p>
            <strong className="block font-heading text-xl">{t("allFine")}</strong>
            {t(shownTab === "mine" && waiting.length ? "mineFine" : "nothingNeeds")}
          </p>
        </div>
      )}

      {soon.length > 0 && (
        <section className="space-y-3">
          <h2 className={H2}>{t("soon")}</h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {soon.map(({ item, place }) => (
              <li key={item.id} className={CARD}>
                <p>
                  <span className="block text-muted-foreground">
                    {[names.place(place), names.time(item.planned_at)].filter(Boolean).join(" · ")}
                  </span>
                  <strong className="block break-words text-lg leading-6">{names.item(item, place)}</strong>
                </p>
                <ReadyPart item={item} place={place} act={act} />
                <ItemActions item={item} place={place} act={act} />
              </li>
            ))}
          </ul>
        </section>
      )}

      <nav aria-label={t("more")} className="grid grid-cols-2 gap-2">
        {rights.start && !before && leads && link("early", t("startEarly"), <Play className={icon} aria-hidden="true" />, true)}
        {rights.start && !before && leads && link("missing", t("playerMissing"), <UsersRound className={icon} aria-hidden="true" />, true)}
        {rights.start && !before && leads && page_(deskHref(slug, "winners"), t("winners"), <Trophy className={icon} aria-hidden="true" />)}
        {rights.people &&
          board.scoring.waiting > 0 &&
          (board.practice
            ? link("matches/asked", t("scorer.waiting", { count: board.scoring.waiting }), <Pencil className={icon} aria-hidden="true" />)
            : page_(
                `/events/${slug}/schedule?scorer=asked`,
                t("scorer.waiting", { count: board.scoring.waiting }),
                <Pencil className={icon} aria-hidden="true" />,
              ))}
        {rights.news && link("message", t("message.title"), <Megaphone className={icon} aria-hidden="true" />)}
        {rights.people && !before && page_(`/work/events/${slug}/roles`, t("giveRole"), <UserCog className={icon} aria-hidden="true" />)}
        {rights.news && board.needs.some((n) => n.kind === "NEWS") && page_(`/work/events/${slug}/news`, t("news"), <Newspaper className={icon} aria-hidden="true" />)}
        {rights.news && page_(`/work/events/${slug}/photos`, t("photos"), <Images className={icon} aria-hidden="true" />)}
        {rights.news && !before && page_(`/work/events/${slug}/front-photos`, tFront("short"), <Images className={icon} aria-hidden="true" />)}
        {/* The public pages of the hidden practice event do not open. */}
        {!board.practice && page_(`/events/${slug}/schedule`, t("schedule"), <CalendarDays className={icon} aria-hidden="true" />)}
      </nav>

      {!rights.start && rights.phase === "PREPARE" && opens && (
        <p className={cn(SOFT, "flex items-start gap-3")}>
          <Clock className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          {t("opensOn", { day: `${opens.days} ${opens.month}` })}
        </p>
      )}
      {rights.phase && <p className="text-muted-foreground">{t(before ? "askOrganizer" : "ladder")}</p>}

      {leads && <AlertsCard slug={slug} purpose={t("alerts")} />}

      {board.actions.length > 0 && (
        <details className={cn(CARD, "group space-y-0")} open={!before && !leads}>
          <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
            <span className={cn(H2, "flex-1")}>{t("lastActions")}</span>
            <ChevronDown className="h-5 w-5 transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <LastActions
            actions={board.actions.slice(0, 15)}
            onUndo={(a) => {
              if (last?.id === a.id) setLast(null);
              void control.undo(a.id, a.label);
            }}
          />
        </details>
      )}
    </div>
  );
}
