"use client";

import type { ControlItem, ControlPlace, MatchPlayer } from "@moc-community/api-client";
import { Megaphone, Phone, Plus, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, H2, Head, MAIN, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON, DARK, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { openMatches, tapPlace } from "@/lib/control";
import { callPlayer, fetchMatchPlayers } from "@/lib/events/control-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

interface OneItem {
  item: ControlItem;
  place: ControlPlace;
  onBack: () => void;
}

/** Who won? One tap is enough; the score can be added in words, or later on its own page. */
export function ResultView({
  item,
  place,
  onBack,
  onResult,
  onMissing,
}: OneItem & { onResult: (winner: "A" | "B" | "", note: string) => void; onMissing: () => void }) {
  const t = useTranslations("control");
  const names = useNames();
  const [note, setNote] = React.useState("");
  return (
    <div className="space-y-5">
      <Head title={t("whoWon")} sub={names.place(place)} onBack={onBack} />
      <p className="text-muted-foreground">{names.group(item)}</p>
      <div className="grid gap-2.5">
        {(["A", "B"] as const).map((side) => (
          <button key={side} type="button" onClick={() => onResult(side, note)} className={cn(BUTTON, LINE, "min-h-16 py-3 text-lg")}>
            <Trophy className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
            <span className="min-w-0 break-words">{names.side(side === "A" ? item.side_a : item.side_b)}</span>
          </button>
        ))}
        {!item.needs_winner && (
          <button type="button" onClick={() => onResult("", note)} className={cn(BUTTON, LINE)}>
            {t("level")}
          </button>
        )}
      </div>
      {item.needs_winner && <p className="text-muted-foreground">{t("levelHint")}</p>}
      {item.live_points ? (
        <p className={SOFT}>{t("pointsStay")}</p>
      ) : (
        <label className="block space-y-1.5">
          <span className="font-semibold">{t("scoreWords")}</span>
          <input
            value={note}
            maxLength={120}
            onChange={(e) => setNote(e.target.value)}
            placeholder="21-15, 21-18"
            className={cn(INPUT, "min-h-13")}
          />
          <span className="block text-muted-foreground">{t("scoreFirst")}</span>
        </label>
      )}
      <button type="button" onClick={onMissing} className={cn(BUTTON, LINE, "w-full")}>
        {t("somebodyMissing")}
      </button>
    </div>
  );
}

/** The places of a race: tap the names in the order they finished. */
export function PlacesView({ item, place, onBack, onSave }: OneItem & { onSave: (order: string[]) => void }) {
  const t = useTranslations("control");
  const names = useNames();
  const [order, setOrder] = React.useState<string[]>([]);
  const [text, setText] = React.useState("");
  const wanted = text.trim().toLocaleLowerCase();
  const shown = item.entries.filter((e) => !wanted || e.name.toLocaleLowerCase().includes(wanted) || order.includes(e.id));
  return (
    <div className="space-y-4">
      <Head title={names.place(place)} sub={t("tookPart", { count: item.entries.length })} onBack={onBack} />
      <div>
        <h2 className={H2}>{t("tapOrder")}</h2>
        <p className="text-muted-foreground">{t("tapOrderHint")}</p>
      </div>
      {item.entries.length === 0 && <p className={SOFT}>{t("nobodyInRace")}</p>}
      {item.entries.length > 12 && (
        <input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-label={t("findName")}
          placeholder={t("findName")}
          className={cn(INPUT, "min-h-13")}
        />
      )}
      <ul className="grid gap-2">
        {shown.map((e) => {
          const at = order.indexOf(e.id) + 1;
          return (
            <li key={e.id}>
              <button
                type="button"
                aria-pressed={at > 0}
                onClick={() => setOrder((old) => tapPlace(old, e.id))}
                className={cn(BUTTON, "min-h-14 w-full justify-between py-2 text-left", at ? "border border-foreground bg-foreground text-background" : LINE)}
              >
                <span className="min-w-0 break-words">{e.name}</span>
                {at > 0 && <span className="shrink-0">{t("rank", { n: at })}</span>}
              </button>
            </li>
          );
        })}
      </ul>
      {order.length > 0 && (
        <button type="button" onClick={() => onSave(order)} className={cn(BUTTON, MAIN, "sticky bottom-3 min-h-15 w-full shadow-lg")}>
          <Trophy className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("postWinners")}
        </button>
      )}
    </div>
  );
}

/** Which match? For the "Player missing" button of the first page. */
export function PickMatch({ places, onBack, onPick }: { places: ControlPlace[]; onBack: () => void; onPick: (id: string) => void }) {
  const t = useTranslations("control");
  const names = useNames();
  const list = openMatches(places);
  return (
    <div className="space-y-4">
      <Head title={t("playerMissing")} onBack={onBack} />
      <h2 className={H2}>{t("whichMatch")}</h2>
      {list.length === 0 && <p className={SOFT}>{t("noOpenMatch")}</p>}
      <ul className="grid gap-2">
        {list.map(({ place, item }) => (
          <li key={item.id}>
            <button type="button" onClick={() => onPick(item.id)} className={cn(BUTTON, LINE, "min-h-16 w-full flex-col items-start gap-0 py-2.5 text-left")}>
              <span className="min-w-0 max-w-full break-words">{names.item(item, place)}</span>
              <span className="text-base font-normal text-muted-foreground">
                {[names.place(place), names.time(item.planned_at)].filter(Boolean).join(" · ")}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function MissingView({
  item,
  place,
  now,
  slug,
  mayCall,
  onBack,
  onMissing,
  onAlert,
  onLate,
}: OneItem & {
  now: number;
  slug: string;
  mayCall: boolean;
  onMissing: (side: "A" | "B" | "BOTH") => void;
  onAlert: () => void;
  onLate: () => void;
}) {
  const t = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const [players, setPlayers] = React.useState<MatchPlayer[] | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [numbers, setNumbers] = React.useState<Record<string, string>>({});
  const [asked, setAsked] = React.useState(false);

  React.useEffect(() => {
    if (!mayCall) return;
    let active = true;
    void orOffline(fetchMatchPlayers(slug, item.id)).then((res) => {
      if (!active) return;
      if (res.ok && res.data) setPlayers(res.data);
      else setProblem(res.status === 0 ? "offlineCall" : "callFailed");
    });
    return () => {
      active = false;
    };
  }, [mayCall, slug, item.id]);

  const call = async (player: MatchPlayer) => {
    setProblem(null);
    const res = await orOffline(callPlayer(slug, item.id, player.id));
    if (!res.ok || !res.data) {
      setProblem(res.status === 0 ? "offlineCall" : res.status === 429 ? "tooManyCalls" : "callFailed");
      return;
    }
    const href = `tel:${res.data.phone}`;
    // Some phones open the call only from a tap: then the button is a link for the second tap.
    setNumbers((old) => ({ ...old, [player.id]: href }));
    window.location.assign(href);
  };

  return (
    <div className="space-y-5">
      <Head title={t("missingTitle")} sub={names.place(place)} onBack={onBack} />
      <div>
        <p className="break-words font-heading text-2xl font-bold leading-8">{names.item(item, place)}</p>
        <p className="text-muted-foreground">
          {item.planned_at
            ? t("plannedNow", { planned: names.time(item.planned_at), now: names.time(new Date(now).toISOString()) })
            : names.group(item)}
        </p>
      </div>
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`help.${problem}`)}
        </p>
      )}
      {mayCall && players && (
        <ul className="grid gap-2">
          {players.map((p) => {
            const name = pickField(locale, p, "name");
            const look = cn(BUTTON, DARK, "min-h-12 shrink-0");
            return (
              <li key={`${p.side}${p.id}`} className={cn(CARD, "flex items-center gap-2 space-y-0")}>
                <span className="min-w-0 flex-1 break-words">
                  <strong className="block text-[17px] leading-6">{name}</strong>
                  <span className="text-muted-foreground">{pickField(locale, p, "village_unit")}</span>
                </span>
                {!p.can_call ? (
                  <span className="shrink-0 text-muted-foreground">{t("noNumber")}</span>
                ) : numbers[p.id] ? (
                  <a href={numbers[p.id]} className={look} aria-label={t("callName", { name })}>
                    <Phone className="h-5 w-5" aria-hidden="true" />
                    {t("callAgain")}
                  </a>
                ) : (
                  <button type="button" onClick={() => void call(p)} className={look} aria-label={t("callName", { name })}>
                    <Phone className="h-5 w-5" aria-hidden="true" />
                    {t("call")}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <button
        type="button"
        disabled={asked}
        onClick={() => {
          setAsked(true);
          onAlert();
        }}
        className={cn(BUTTON, LINE, "w-full")}
      >
        <Megaphone className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t(asked ? "alertSent" : "alertBoth")}
      </button>
      <section className="space-y-2">
        <h2 className={H2}>{t("whoMissing")}</h2>
        <div className="grid gap-2">
          {(["A", "B"] as const).map((side) => (
            <button key={side} type="button" onClick={() => onMissing(side)} className={cn(BUTTON, LINE, "py-2")}>
              <span className="min-w-0 break-words">{names.side(side === "A" ? item.side_a : item.side_b)}</span>
            </button>
          ))}
          <button type="button" onClick={() => onMissing("BOTH")} className={cn(BUTTON, LINE)}>
            {t("bothMissing")}
          </button>
        </div>
        <p className="text-muted-foreground">{t("missingHint")}</p>
      </section>
      {mayCall && (
        <>
          <p className="text-muted-foreground">{t("callNote")}</p>
          <section className="space-y-2 border-t border-border pt-4">
            <h2 className={H2}>{t("lateQuestion")}</h2>
            <p>{t("lateOnlyFree")}</p>
            <button type="button" onClick={onLate} className={cn(BUTTON, LINE, "w-full")}>
              <Plus className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("lateAdd")}
            </button>
          </section>
        </>
      )}
    </div>
  );
}
