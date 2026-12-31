"use client";

import type { ControlItem, ControlPlace, MatchPlayer } from "@moc-community/api-client";
import { Megaphone, Phone, Plus, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, H2, Head, MAIN, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { PlacesLine, PlacesList } from "@/components/domain/scoring/places-list";
import { orOffline } from "@/lib/connection";
import { openMatches } from "@/lib/control";
import { callPlayer, fetchMatchPlayers } from "@/lib/events/control-api";
import { pickField } from "@/lib/pick";
import { hasFirst, tapRank, type PlaceRow } from "@/lib/places";
import { cn } from "@/lib/utils";

interface OneItem {
  item: ControlItem;
  place: ControlPlace;
  onBack: () => void;
}

/** The places of a race: 1, 2 or 3 beside the names (spec 081). */
export function PlacesView({ item, place, onBack, onSave }: OneItem & { onSave: (rows: PlaceRow[]) => void }) {
  const t = useTranslations("control");
  const tPlaces = useTranslations("places");
  const names = useNames();
  const [rows, setRows] = React.useState<PlaceRow[]>([]);
  return (
    <div className="space-y-4">
      <Head title={names.place(place)} sub={t("tookPart", { count: item.entries.length })} onBack={onBack} />
      {item.entries.length === 0 ? (
        <p className={SOFT}>{t("nobodyInRace")}</p>
      ) : (
        <>
          <p>{tPlaces("hint")}</p>
          <PlacesList names={item.entries} rows={rows} onTap={(id, rank) => setRows((old) => tapRank(old, id, rank))} />
        </>
      )}
      {rows.length > 0 && (
        <div className="sticky bottom-20 z-10 space-y-1.5 rounded-xl border border-foreground bg-background p-2.5 shadow-lg lg:bottom-3">
          <PlacesLine names={item.entries} rows={rows} />
          <button type="button" disabled={!hasFirst(rows)} onClick={() => onSave(rows)} className={cn(BUTTON, MAIN, "w-full")}>
            <Trophy className="h-5 w-5 shrink-0" aria-hidden="true" />
            {tPlaces(hasFirst(rows) ? "show" : "needFirst")}
          </button>
        </div>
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
  mayFinish,
  leads,
  onBack,
  onMissing,
  onAlert,
  onLate,
}: OneItem & {
  now: number;
  slug: string;
  mayCall: boolean;
  /** Whoever leads the event closes a match to which nobody comes. */
  leads: boolean;
  /** Else only "both": saying that one side did not come gives the match to the other. */
  mayFinish: boolean;
  /** `close`: nobody comes any more. Else both are only late. */
  onMissing: (side: "A" | "B" | "BOTH", close?: boolean) => void;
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
          {(mayFinish ? (["A", "B"] as const) : []).map((side) => (
            <button key={side} type="button" onClick={() => onMissing(side)} className={cn(BUTTON, LINE, "py-2")}>
              <span className="min-w-0 break-words">{names.side(side === "A" ? item.side_a : item.side_b)}</span>
            </button>
          ))}
          {leads && (
            <button type="button" onClick={() => onMissing("BOTH", true)} className={cn(BUTTON, LINE, "py-2")}>
              {t("bothNever")}
            </button>
          )}
          {item.status !== "ASIDE" && (
            <button type="button" onClick={() => onMissing("BOTH")} className={cn(BUTTON, LINE, "py-2")}>
              {t("bothLate")}
            </button>
          )}
        </div>
        <p className="text-muted-foreground">{t(mayFinish ? "missingHint" : "missingAsk")}</p>
        {leads && <p className="text-muted-foreground">{t(item.needs_winner ? "bothNeverKnockout" : "bothNeverTable")}</p>}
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
