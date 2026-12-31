"use client";

import type { ControlItem, ControlPlace } from "@moc-community/api-client";
import { BellRing, Check, Play, RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { MAIN, useNames, type ItemDo } from "@/components/domain/control/bits";
import { FinishPanel } from "@/components/domain/control/finish-panel";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { mayFinish } from "@/lib/control";
import type { ShownMatch } from "@/lib/control-matches";
import { cn } from "@/lib/utils";

const PAIR = "grid grid-cols-2 gap-2";
const TEXT = "min-h-12 text-left font-semibold text-primary underline underline-offset-4";

/**
 * The way of a match (spec 057): starts soon, start, finish, and open again. People tap it, no clock does.
 * What a button still asks opens on the card itself.
 */
export function MatchButtons({
  item,
  place,
  act,
  match,
  onlySoon = false,
}: {
  item: ControlItem;
  place: ControlPlace;
  act: ItemDo;
  /** From the list of all matches: also finished ones, with what stands in the way. */
  match?: ShownMatch;
  /** Another match still runs here: this one can only be announced. */
  onlySoon?: boolean;
}) {
  const t = useTranslations("control");
  const names = useNames();
  const [panel, setPanel] = React.useState<"" | "soon" | "finish" | "open" | "mistake">("");
  const about = names.item(item, place);
  const finishes = mayFinish(item);
  const close = () => setPanel("");
  // Another phone moved the match meanwhile: what was asked does not fit any more.
  React.useEffect(() => setPanel(""), [item.status, item.id]);

  const button = (text: string, onClick: () => void, look: string, icon?: React.ReactNode) => (
    <button type="button" onClick={onClick} aria-label={`${text}: ${about}`} className={cn(BUTTON, "px-2 leading-5", look)}>
      {icon}
      {text}
    </button>
  );

  if (panel === "soon" && act.soon) {
    const announce = act.soon;
    const say = (minutes: 15 | 30) => {
      close();
      announce(item, place, minutes);
    };
    return (
      <div className="space-y-3 border-t border-border pt-3">
        <p className="text-muted-foreground">{t("soonHint")}</p>
        <div className={PAIR}>
          {button(t("inMinutes", { n: 30 }), () => say(30), DARK)}
          {button(t("inMinutes", { n: 15 }), () => say(15), DARK)}
        </div>
        {button(t("cancel"), close, cn(LINE, "w-full"))}
      </div>
    );
  }

  if (panel === "finish") {
    return (
      <FinishPanel
        item={item}
        game={act.games.find((g) => g.id === place.module_id)}
        leads={act.leads}
        adds={item.status === "DONE"}
        onFinish={(result) => {
          close();
          act.finish(item, place, result);
        }}
        onLater={() => {
          close();
          act.later(item, place);
        }}
        onMissing={() => act.open(`missing/${item.id}`)}
        onCancel={close}
      />
    );
  }

  if (panel === "mistake" && act.notLive) {
    const takeBack = act.notLive;
    return (
      <div className="space-y-3">
        <div role="alert" className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
          <strong className="block">{t("notLiveAsk")}</strong>
          <p className="break-words">
            {match?.score ? t("notLiveScore", { score: match.score }) : t(item.live_points ? "notLivePoints" : "notLiveNoPoints")}
          </p>
          <p>{t("notLiveKeeps")}</p>
        </div>
        <div className="grid gap-2">
          {button(
            t("notLiveYes"),
            () => {
              close();
              takeBack(item, place);
            },
            MAIN,
          )}
          {button(t("notLiveNo"), close, LINE)}
        </div>
      </div>
    );
  }

  if (panel === "open" && match) {
    return (
      <div className="space-y-3">
        <div role="alert" className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
          {match.blocked_by ? (
            <p className="break-words">
              {t("openAgainBlocked", { what: match.blocked_by })} {t(act.change ? "changeResult.useIt" : "changeResult.askAdmin")}
            </p>
          ) : (
            <>
              <strong className="block">{t("openAgainAsk")}</strong>
              <p>{t("openAgainTakes")}</p>
              {match.posted && <p>{t("openAgainPosted")}</p>}
            </>
          )}
        </div>
        <div className={match.blocked_by ? "grid" : PAIR}>
          {!match.blocked_by &&
            button(
              t("openAgainYes"),
              () => {
                close();
                act.reopen(item, place);
              },
              MAIN,
            )}
          {button(t("cancel"), close, LINE)}
        </div>
      </div>
    );
  }

  const soon =
    act.soon && button(t("soonButton"), () => setPanel("soon"), LINE, <BellRing className="h-5 w-5 shrink-0" aria-hidden="true" />);
  const check = <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />;

  if (item.status === "DONE") {
    if (!act.leads) return null;
    return (
      <div className="grid gap-2">
        {match?.missing && button(t("addResult"), () => setPanel("finish"), DARK)}
        {match && !match.missing && !match.waiting && act.change && button(t("changeResult.title"), () => act.change?.(item), LINE)}
        {button(t("openAgain"), () => setPanel("open"), LINE, <RotateCcw className="h-5 w-5 shrink-0" aria-hidden="true" />)}
      </div>
    );
  }
  if (!item.sides_known) return <p className="text-muted-foreground">{t("waitsForMatch")}</p>;
  if (item.status === "ASIDE") {
    return (
      <div className="grid gap-2">
        {button(t("bothHere"), () => act.back(item, place), LINE)}
        {act.leads && button(t("stillMissing"), () => act.open(`missing/${item.id}`), LINE)}
        {finishes && (
          <button type="button" onClick={() => setPanel("finish")} aria-label={`${t("alreadyPlayed")}: ${about}`} className={TEXT}>
            {t("alreadyPlayed")}
          </button>
        )}
      </div>
    );
  }
  if (item.status === "LIVE") {
    const final = item.state === "RESULTS";
    // Whoever scores without the rights of an event admin finishes on the score page, once somebody has won.
    const game = act.games.find((g) => g.id === place.module_id);
    const here = act.leads || (finishes && final) || (finishes && item.state === "LIVE" && game?.style !== "CRICKET_INNINGS");
    return (
      <>
        {final && finishes && <p className="font-semibold">{t("scoreFinal")}</p>}
        {!finishes && <p className="text-muted-foreground">{t("onlyStarts")}</p>}
        {here && button(t("finish"), () => (final ? act.finish(item, place, null) : setPanel("finish")), cn(DARK, "w-full"), check)}
        {item.may_count && (
          <Link href={`/work/score/${item.id}`} aria-label={`${t("countLive")}: ${about}`} className={cn(BUTTON, LINE, "w-full")}>
            {t("countLive")}
          </Link>
        )}
        {act.notLive && (
          <button type="button" onClick={() => setPanel("mistake")} aria-label={`${t("notLive")}: ${about}`} className={TEXT}>
            {t("notLive")}
          </button>
        )}
      </>
    );
  }
  if (onlySoon) return item.soon_at || !soon ? null : <div className="grid">{soon}</div>;
  return (
    <>
      <div className={soon ? PAIR : "grid"}>
        {soon}
        {button(t("start"), () => act.start(item, place), MAIN, <Play className="h-5 w-5 shrink-0" aria-hidden="true" />)}
      </div>
      {finishes && (
        <button type="button" onClick={() => setPanel("finish")} aria-label={`${t("alreadyPlayed")}: ${about}`} className={TEXT}>
          {t("alreadyPlayed")}
        </button>
      )}
    </>
  );
}
