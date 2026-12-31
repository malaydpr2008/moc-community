"use client";

import type { ControlPlace } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { CARD, Head, ItemActions, ReadyPart, Said, SOFT, useNames, type ItemDo } from "@/components/domain/control/bits";
import { ChangeView } from "@/components/domain/control/change-view";
import { EarlyView } from "@/components/domain/control/early-view";
import { LateView } from "@/components/domain/control/late-view";
import { MissingView, PickMatch, PlacesView } from "@/components/domain/control/match-views";
import { MatchCard, MatchesView } from "@/components/domain/control/matches-view";
import { MessageView } from "@/components/domain/control/message-view";
import { ScorerView } from "@/components/domain/control/scorer-views";
import { useControl } from "@/components/domain/control/use-control";
import { useItemDo } from "@/components/domain/control/use-item-do";
import type { View } from "@/components/domain/control/use-view";
import { BUTTON, DARK } from "@/components/domain/news/bits";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { findItem, findOver, mayFinish } from "@/lib/control";
import { gameHref } from "@/lib/event-desk";
import { placeOf } from "@/lib/control-matches";
import { giveMatch } from "@/lib/events/control-api";
import { stageHref } from "@/lib/events/stage";
import { cn } from "@/lib/utils";

/** These views also show matches that are over, or not among the next ones of their place. */
const ALL_MATCHES = ["matches", "match", "missing", "scorer", "code", "change"];

/**
 * What an admin can do with the matches of one event: the same on Control and in the sheet over the
 * schedule, the monitor and the page of a match (spec 069). `after`: where a tap leads.
 */
export function useDesk(slug: string, ready: boolean, view: View, after: () => void) {
  const t = useTranslations("control");
  const names = useNames();
  const control = useControl(slug, ready, ALL_MATCHES.includes(view.name));
  const item = useItemDo(control, view.open, after);
  const { act: taps, setLast } = item;
  const rights = control.board?.rights;
  const leads = Boolean(rights && (rights.manages || rights.phase !== ""));
  // Whoever scores holds the match. If anything speaks against it, the page of the match says so.
  const myself: ItemDo["myself"] = (it, place) =>
    void orOffline(giveMatch(slug, it.id, { member_id: null, instead_of: null, sure: false, asked_for: false })).then((res) => {
      if (!res.ok) return view.open(`scorer/${it.id}`);
      setLast({ id: null, text: t("said.MYSELF", { what: names.item(it, place) }), what: "" });
      void control.reload();
    });
  // A scorer has the buttons of the one match on its card and needs no others.
  const act: ItemDo = {
    ...taps,
    soon: leads ? taps.soon : undefined,
    myself: rights?.people ? myself : undefined,
    change: rights?.manages ? (it) => view.open(`change/${it.id}`) : undefined,
    stage: (it) => stageHref(slug, it.id),
  };
  return { ...item, control, act, leads };
}

export type Desk = ReturnType<typeof useDesk>;

/** What the last tap did, with Undo. */
export function DeskSaid({ desk }: { desk: Desk }) {
  const t = useTranslations("control");
  const { last, undoLast, waits } = desk;
  if (!last) return null;
  return (
    <Said text={last.text} onUndo={last.id ? () => void undoLast() : undefined}>
      {waits && <p className="font-normal">{t("sentLater")}</p>}
    </Said>
  );
}

/** A programme or a race that is over: the way to open it again, or to correct its places. */
function OverView({ slug, place, id, onBack }: { slug: string; place: ControlPlace; id: string; onBack: () => void }) {
  const t = useTranslations("stagePage");
  const tc = useTranslations("control");
  const names = useNames();
  const stage = place.kind === "STAGE";
  return (
    <div className="space-y-4">
      <Head title={names.place(place)} onBack={onBack} />
      <div className={cn(SOFT, "space-y-3")}>
        <p className="font-bold">{stage ? t("over") : tc("alreadyDone")}</p>
        {stage && <p>{t("overHint")}</p>}
        <Link href={stage ? stageHref(slug, id) : gameHref(slug, place.module_slug, "winners", id)} className={cn(BUTTON, DARK, "w-full")}>
          {t(stage ? "reopen" : "places")}
        </Link>
      </div>
    </div>
  );
}

/** One view of the desk, such as one match or who scores it. */
export function DeskView({
  slug,
  desk,
  view,
  sub = "",
  back,
  backFromScorer = back,
  nextMatches,
}: {
  slug: string;
  desk: Desk;
  view: View;
  sub?: string;
  back: () => void;
  backFromScorer?: () => void;
  /** Under "given": the way to the next match that needs a scorer. */
  nextMatches: React.ReactNode;
}) {
  const t = useTranslations("control");
  const names = useNames();
  const { session } = useAuth();
  const [gave, setGave] = React.useState({ id: "", text: "" });
  const { control, act, start, tap, label, setLast, leads } = desk;
  const { board, now } = control;
  if (!board) return null;
  const { rights, places } = board;
  const listed = control.matches?.matches.find((m) => m.id === view.id);
  const found = !view.id
    ? null
    : (findItem(places, view.id) ??
      (listed && control.matches ? { item: listed, place: placeOf(listed, control.matches) } : null));

  if (view.name === "matches" && leads) {
    return (
      <MatchesView
        key={view.id}
        slug={slug}
        control={control}
        act={act}
        first={view.id === "missing" || view.id === "asked" ? view.id : "all"}
        sub={sub}
        onBack={back}
      >
        <DeskSaid desk={desk} />
      </MatchesView>
    );
  }
  if (view.name === "change" && rights.manages) {
    if (!control.matches && !control.problem) {
      return (
        <div className="space-y-4">
          <Head title={t("changeResult.title")} onBack={back} />
          <LoadingBox className="h-72 rounded-xl bg-secondary" />
        </div>
      );
    }
    if (listed?.status === "DONE" && control.matches) {
      return (
        <ChangeView
          key={listed.id}
          slug={slug}
          match={listed}
          games={control.matches.games}
          onBack={back}
          onSaved={(text) => {
            setLast({ id: null, text, what: "" });
            void control.reload();
            back();
          }}
        />
      );
    }
  }
  if (view.name === "early") {
    return <EarlyView board={board} now={now} onBack={back} onStart={start} />;
  }
  if (view.name === "message" && rights.news) return <MessageView slug={slug} onBack={back} />;
  if (view.name === "late" && rights.call) return <LateView slug={slug} onBack={back} />;
  if (view.name === "missing" && !view.id) {
    return <PickMatch places={places} onBack={back} onPick={(id) => view.open(`missing/${id}`)} />;
  }
  // Before the first day nothing can be started yet, but who scores can be chosen.
  const scorer = view.name === "scorer" || view.name === "code" || (view.name === "match" && !rights.start);
  if (scorer && rights.people && found) {
    return (
      <ScorerView
        key={found.item.id}
        slug={slug}
        item={found.item}
        place={found.place}
        me={String(session.profile?.id ?? "")}
        code={view.name === "code"}
        onCode={() => view.open(`code/${found.item.id}`)}
        onBack={backFromScorer}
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
            {nextMatches}
          </div>
        )}
      </ScorerView>
    );
  }
  // A match that is not among the next ones of its place comes with the whole list.
  if (view.id && !found && !control.matches && !control.problem) {
    return (
      <div className="space-y-4">
        <Head title={t(scorer ? "scorer.who" : "title")} onBack={back} />
        <LoadingBox className="h-72 rounded-xl bg-secondary" />
      </div>
    );
  }
  const over = found || !leads ? null : findOver(places, view.id);
  if (over) return <OverView slug={slug} place={over} id={view.id} onBack={back} />;
  const alreadyDone = (
    <div className="space-y-4">
      <Head title={t("title")} onBack={back} />
      <p className={SOFT}>{t(rights.start ? "alreadyDone" : "notOpenYet")}</p>
    </div>
  );
  if (!found || !rights.start) return alreadyDone;
  const { item, place } = found;
  if (view.name === "match") {
    if (listed && control.matches) {
      return (
        <div className="space-y-4">
          <Head title={names.place(place)} onBack={back} />
          <ul>
            <MatchCard match={listed} games={control.matches.games} slug={slug} act={act} />
          </ul>
        </div>
      );
    }
    return (
      <div className="space-y-4">
        <Head title={names.place(place)} onBack={back} />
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
        onBack={back}
        onSave={(rows) =>
          void tap(
            "PODIUM",
            { category_id: item.id },
            { places: rows.map((r) => ({ rank: r.rank, registration_id: r.id })) },
            names.place(place),
            t("said.PODIUM", { what: names.place(place) }),
          )
        }
      />
    );
  }
  if (view.name === "missing") {
    const gone = (side: "A" | "B" | "BOTH", close: boolean) =>
      side === "BOTH"
        ? t(close ? "said.NOBODY" : "said.ASIDE")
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
        leads={leads}
        onBack={back}
        onMissing={(side, close = false) =>
          void tap("NOT_HERE", { match_id: item.id }, { side, open: true, ...(close && { close }) }, label(item, place), gone(side, close))
        }
        onAlert={() => void control.act("CALL_BOTH", { match_id: item.id }, {}, label(item, place))}
        onLate={() => view.open("late")}
      />
    );
  }
  return alreadyDone;
}
