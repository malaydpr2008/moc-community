"use client";

import { AlarmClock, CalendarDays, Check, ChevronDown, ChevronRight, Clock, HandHeart, ListChecks, Newspaper, Pencil, Play, UsersRound } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { CARD, Choice, H2, Head, ItemActions, NeedCard, PlaceCard, ReadyPart, Said, SOFT, Tag, useNames } from "@/components/domain/control/bits";
import { LateView } from "@/components/domain/control/late-view";
import { LimitsView } from "@/components/domain/control/limits-view";
import { MissingView, PickMatch, PlacesView } from "@/components/domain/control/match-views";
import { MatchCard, MatchesView } from "@/components/domain/control/matches-view";
import { ControlNotes, LastActions } from "@/components/domain/control/notes";
import { ScorerView } from "@/components/domain/control/scorer-views";
import { DelayView, EarlyView } from "@/components/domain/control/time-views";
import { useControl } from "@/components/domain/control/use-control";
import type { ItemDo } from "@/components/domain/control/bits";
import { useItemDo } from "@/components/domain/control/use-item-do";
import { useView } from "@/components/domain/control/use-view";
import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, DARK, LINE, useSignedIn } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { giveMatch } from "@/lib/events/control-api";
import { placeOf } from "@/lib/control-matches";
import { daysUntil, findItem, mayFinish, needsFor, startsSoon, type NeedTab } from "@/lib/control";
import { todayIso } from "@/lib/events/dates";
import { bigDate } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";
import { mayAnnounce } from "@/lib/roles";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** These pages also show matches that are over, or not among the next ones of their place. */
const ALL_MATCHES = ["matches", "match", "missing", "scorer", "code"];

/** One page for everything that happens at the event (spec 046), for the owner, the event admins
 * and helpers with a task. Each sees only what they may do. */
export function ControlPage({ slug }: { slug: string }) {
  const t = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const { session } = useAuth();
  const ready = useSignedIn(`/work/events/${slug}/control`);
  const view = useView();
  const control = useControl(slug, ready, ALL_MATCHES.includes(view.name));
  const [gave, setGave] = React.useState({ id: "", text: "" });
  const { act: taps, start, tap, label, last, waits, setLast, undoLast, trouble } = useItemDo(control, view.open, () => {
    // Whoever works through the list of matches stays in it.
    if (view.name !== "matches") view.close();
  });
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
  // Whoever scores holds the match. If anything speaks against it, the page of the match says so.
  const myself: ItemDo["myself"] = (item, place) =>
    void orOffline(giveMatch(slug, item.id, { member_id: null, instead_of: null, sure: false, asked_for: false })).then((res) => {
      if (!res.ok) return view.open(`scorer/${item.id}`);
      setLast({ id: null, text: t("said.MYSELF", { what: names.item(item, place) }), what: "" });
      void control.reload();
    });
  const leads = rights.manages || rights.phase !== "";
  // Somebody with one match has its buttons on the card and needs no others.
  const manyMatches = mayAnnounce(session.profile?.roles, leads);
  const act: ItemDo = { ...taps, soon: manyMatches ? taps.soon : undefined, myself: rights.people ? myself : undefined };
  const before = board.event_phase === "before";
  const listed = control.matches?.matches.find((m) => m.id === view.id);
  const found = !view.id
    ? null
    : (findItem(places, view.id) ??
      (listed && control.matches ? { item: listed, place: placeOf(listed, control.matches) } : null));
  const me = session.profile ? pickField(locale, session.profile, "full_name") : "";
  const role = rights.manages ? "" : rights.phase ? t("eventAdmin") : t("helper");
  const said = last && (
    <Said text={last.text} onUndo={last.id ? () => void undoLast() : undefined}>
      {waits && <p className="font-normal">{t("sentLater")}</p>}
    </Said>
  );

  const page = (() => {
    if (!view.name) return null;
    if (view.name === "matches" && leads) {
      return (
        <MatchesView
          key={view.id}
          slug={slug}
          control={control}
          act={act}
          first={view.id === "missing" || view.id === "asked" ? view.id : "all"}
          sub={[me, role].filter(Boolean).join(", ")}
          onBack={view.close}
        >
          {said}
        </MatchesView>
      );
    }
    if (view.name === "early") {
      return <EarlyView board={board} now={now} onBack={view.close} onStart={start} />;
    }
    if (view.name === "delay" && rights.times) {
      return (
        <DelayView
          board={board}
          now={now}
          onBack={view.close}
          onShift={(s) =>
            void tap(
              "SHIFT",
              {},
              { minutes: s.minutes, place: s.place, finals: s.finals, tell: s.tell },
              s.place ? names.place(places.find((p) => p.key === s.place) ?? places[0]) : t("allPlaces"),
              t(s.minutes > 0 ? "said.SHIFT" : "said.SHIFT_EARLIER", { minutes: Math.abs(s.minutes) }),
            )
          }
          onBreak={(minutes, rain) =>
            void tap(
              "BREAK",
              {},
              rain ? { minutes, title: "Rain", title_hi: "बारिश" } : { minutes, title: "Break", title_hi: "विराम" },
              t(rain ? "rain" : "breakTitle"),
              t("said.BREAK", { minutes }),
            )
          }
          onGoOn={() => void tap("GO_ON", {}, {}, t("goOn"), t("said.GO_ON"))}
        />
      );
    }
    if (view.name === "limits" && rights.manages) {
      return (
        <LimitsView
          slug={slug}
          board={board}
          onBack={view.close}
          onSaved={() => {
            setLast({ id: null, text: t("limitsSaved"), what: "" });
            void control.reload();
            view.close();
          }}
        />
      );
    }
    if (view.name === "late" && rights.call) return <LateView slug={slug} onBack={view.close} />;
    if (view.name === "missing" && !view.id) {
      return <PickMatch places={places} onBack={view.close} onPick={(id) => view.open(`missing/${id}`)} />;
    }
    if ((view.name === "scorer" || view.name === "code") && rights.people && found) {
      return (
        <ScorerView
          key={found.item.id}
          slug={slug}
          item={found.item}
          place={found.place}
          me={String(session.profile?.id ?? "")}
          code={view.name === "code"}
          onCode={() => view.open(`code/${found.item.id}`)}
          onBack={() => window.history.back()}
          onOther={(id) => view.open(`scorer/${id}`)}
          onSaid={(text) => {
            setGave({ id: found.item.id, text });
            void control.reload();
            if (view.name === "code") view.swap(`scorer/${found.item.id}`);
          }}
        >
          {gave.id === found.item.id && (
            <div className="space-y-2">
              <Said text={gave.text} />
              {/* The next match is one tap away. */}
              {board.practice ? (
                <button type="button" onClick={() => view.swap("matches")} className={cn(BUTTON, LINE, "w-full")}>
                  {t("scorer.nextMatches")}
                </button>
              ) : (
                <Link href={`/events/${slug}/schedule?scorer=${board.scoring.waiting ? "asked" : "free"}`} className={cn(BUTTON, LINE, "w-full")}>
                  {t("scorer.nextMatches")}
                </Link>
              )}
            </div>
          )}
        </ScorerView>
      );
    }
    // A match that is not among the next ones of its place comes with the whole list.
    if ((view.name === "scorer" || view.name === "code") && rights.people && !control.matches && !control.problem) {
      return (
        <div className="space-y-4">
          <Head title={t("scorer.who")} onBack={view.close} />
          <LoadingBox className="h-72 rounded-xl bg-secondary" />
        </div>
      );
    }
    const alreadyDone = (
      <div className="space-y-4">
        <Head title={t("title")} onBack={view.close} />
        <p className={SOFT}>{t(rights.start ? "alreadyDone" : "notOpenYet")}</p>
      </div>
    );
    if (!found || !rights.start) return alreadyDone;
    const { item, place } = found;
    if (view.name === "match") {
      if (listed && control.matches) {
        return (
          <div className="space-y-4">
            <Head title={names.place(place)} onBack={view.close} />
            <ul>
              <MatchCard match={listed} games={control.matches.games} slug={slug} act={act} />
            </ul>
          </div>
        );
      }
      return (
        <div className="space-y-4">
          <Head title={names.place(place)} onBack={view.close} />
          <div className={CARD}>
            <p className="break-words font-heading text-2xl font-bold leading-8">{names.item(item, place)}</p>
            <p className="text-muted-foreground">
              {[names.group(item), item.planned_at ? names.time(item.planned_at) : ""].filter(Boolean).join(" · ")}
            </p>
            <ReadyPart item={item} place={place} act={act} />
            <ItemActions item={item} place={place} act={act} />
          </div>
        </div>
      );
    }
    if (item.status === "DONE") return alreadyDone;
    if (view.name === "places") {
      return (
        <PlacesView
          key={item.id}
          item={item}
          place={place}
          onBack={view.close}
          onSave={(order) =>
            void tap(
              "PODIUM",
              { category_id: item.id },
              { places: order.map((id, i) => ({ rank: i + 1, registration_id: id })) },
              names.place(place),
              t("said.PODIUM", { what: names.place(place) }),
            )
          }
        />
      );
    }
    if (view.name === "missing") {
      const gone = (side: "A" | "B" | "BOTH") =>
        side === "BOTH"
          ? t("said.ASIDE")
          : t("said.NOT_HERE", { name: names.side(side === "A" ? item.side_b : item.side_a) });
      return (
        <MissingView
          key={item.id}
          item={item}
          place={place}
          now={now}
          slug={slug}
          mayCall={rights.call}
          mayFinish={mayFinish(item)}
          onBack={view.close}
          onMissing={(side) => void tap("NOT_HERE", { match_id: item.id }, { side, open: true }, label(item, place), gone(side))}
          onAlert={() => void control.act("CALL_BOTH", { match_id: item.id }, {}, label(item, place))}
          onLate={() => view.open("late")}
        />
      );
    }
    return alreadyDone;
  })();

  if (page) {
    return (
      <div className="mx-auto max-w-3xl space-y-4 pb-10">
        {page}
        <ControlNotes control={control} />
      </div>
    );
  }

  // The job of a volunteer ends with the result; the score page is not theirs any more.
  const has = (role_: string) => (session.profile?.roles ?? []).some((r) => r.role === role_);
  const confirmed = board.actions.some((a) => (a.kind === "RESULT" || a.kind === "PODIUM") && !a.undone);
  const waiting = needsFor(board, "all");
  const mine = needsFor(board, "mine");
  const shownTab = tab ?? (before ? "all" : !leads ? "places" : rights.area && mine.length ? "mine" : "all");
  const needs = shownTab === "mine" ? mine : waiting;
  // Matches are the area "Games"; the others see them under "All".
  const soon =
    rights.start && !before && manyMatches && shownTab !== "places" && (shownTab === "all" || rights.area === "GAMES")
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
        {board.pause && <Tag>{pickField(locale, board.pause, "title")}</Tag>}
      </Head>
      <ControlNotes control={control} trouble={trouble} />
      {said}
      {before && days !== null && days > 0 && (
        <p className="font-heading text-[25px] font-bold leading-8">{t("daysLeft", { count: days })}</p>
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
            <PlaceCard key={p.key} slug={slug} place={p} now={now} may={rights.start} orders={leads || has("STAGE")} posts={manyMatches} act={act} />
          ))}
          {places.length === 0 && (leads ? <li className={SOFT}>{t("noPlaces")}</li> : <li className={cn(SOFT, "space-y-3 sm:col-span-2")}>
            <p className="font-heading text-xl font-bold">{t(has("STAGE") ? "noStage" : confirmed ? "scorer.done" : "scorer.noMatch")}</p>
            {!has("STAGE") && (
              <Link href={board.practice ? `/events/${slug}/volunteer` : `/events/${slug}/schedule?scorer=free`} className={cn(BUTTON, LINE, "w-full")}>
                {t("scorer.moreMatches")}
              </Link>
            )}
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
        {rights.start && !before && manyMatches && link("early", t("startEarly"), <Play className={icon} aria-hidden="true" />, true)}
        {rights.start && !before && manyMatches && link("missing", t("playerMissing"), <UsersRound className={icon} aria-hidden="true" />, true)}
        {rights.times && link("delay", t("runningLate"), <Clock className={icon} aria-hidden="true" />)}
        {rights.manages && link("limits", t("limits"), <AlarmClock className={icon} aria-hidden="true" />)}
        {rights.people &&
          board.scoring.waiting > 0 &&
          (board.practice
            ? link("matches/asked", t("scorer.waiting", { count: board.scoring.waiting }), <Pencil className={icon} aria-hidden="true" />)
            : page_(
                `/events/${slug}/schedule?scorer=asked`,
                t("scorer.waiting", { count: board.scoring.waiting }),
                <Pencil className={icon} aria-hidden="true" />,
              ))}
        {rights.people && page_(`/work/events/${slug}/volunteers`, t("volunteers"), <HandHeart className={icon} aria-hidden="true" />)}
        {rights.news && page_(`/work/events/${slug}/news`, t("news"), <Newspaper className={icon} aria-hidden="true" />)}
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
