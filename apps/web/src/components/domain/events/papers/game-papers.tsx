"use client";

import type { FestivalDetail } from "@moc-community/api-client";
import { Minus, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Pick } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { CodeSheets } from "@/components/domain/events/papers/code-sheets";
import { DrawSheet } from "@/components/domain/events/papers/draw-sheet";
import { InningsSheet } from "@/components/domain/events/papers/innings-sheet";
import { RaceSheet, StageSheet, TeamSheet } from "@/components/domain/events/papers/list-sheets";
import type { PaperCommon } from "@/components/domain/events/papers/paper-frame";
import { PointSheet } from "@/components/domain/events/papers/point-sheet";
import { keepInAddress, PrintFrame, TickRow, usePack } from "@/components/domain/events/papers/print-frame";
import { ScoreCards } from "@/components/domain/events/papers/score-cards";
import { WinnersSheet } from "@/components/domain/events/papers/winners-sheet";
import { UncheckedPeopleNote } from "@/components/domain/events/papers/unchecked-people-note";
import { INPUT } from "@/components/domain/news/bits";
import { formatDate } from "@/lib/events/dates";
import { sideText, type PaperGameRow, type PaperGroupRow, type PaperMatchRow } from "@/lib/events/paper-words";
import {
  gameKind,
  groupKind,
  HAS_EMPTY,
  matchChoices,
  onlyMatches,
  paperFits,
  papersHref,
  papersOf,
  PER_MATCH,
  type GamePaper,
  type PapersView,
} from "@/lib/events/papers";
import { printMatchKey } from "@/lib/events/innings-sheet";
import { pick, pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const CARDS_ON_A_PAGE = 4;
const MOST_EMPTY = 20;

type Card = { group?: PaperGroupRow; match?: PaperMatchRow };

/** The chosen papers of one game, one kind after the other. Score cards of all groups share their pages. */
function Sheets({
  common,
  game,
  groups,
  ticks,
  which,
  empty,
}: {
  common: PaperCommon;
  game: PaperGameRow;
  groups: PaperGroupRow[];
  ticks: readonly GamePaper[];
  which: string;
  empty: number;
}) {
  const nodes: React.ReactNode[] = [];
  const only = groups.length === 1 ? groups[0] : undefined;
  const all: Card[] = onlyMatches<PaperMatchRow, PaperGroupRow>(groups, which).flatMap((group) => group.matches.map((match) => ({ group, match })));
  // For one day in the order in which they are played.
  if (which.startsWith("day:")) all.sort((a, b) => (a.match?.scheduled_at ?? "").localeCompare(b.match?.scheduled_at ?? ""));
  for (const paper of ticks) {
    const here = groups.filter((g) => paperFits(paper, game, g));
    const cards = all.filter((c) => here.some((g) => g.id === c.group?.id));
    // Without a match to print, whoever ticks this wants a sheet to write on.
    const blanks = cards.length ? empty : Math.max(1, empty);
    for (let i = 0; i < blanks * (paper === "cards" ? CARDS_ON_A_PAGE : 1); i += 1) cards.push({ group: only });
    const key = (c: Card, i: number) => `${paper}-${c.group?.id ?? ""}-${c.match?.match_number ?? `empty${i}`}`;
    if (paper === "draw") {
      for (const group of here) nodes.push(<DrawSheet key={`draw-${group.id}`} {...common} game={game} group={group} />);
    } else if (paper === "cards") {
      nodes.push(<ScoreCards key="cards" {...common} game={game} cards={cards} />);
    } else if (paper === "points") {
      cards.forEach((c, i) => nodes.push(<PointSheet key={key(c, i)} {...common} game={game} {...c} />));
    } else if (paper === "innings" || paper === "superOver") {
      cards.forEach((c, i) => {
        for (const innings of [1, 2] as const) {
          nodes.push(<InningsSheet key={`${key(c, i)}-${innings}`} {...common} game={game} {...c} innings={innings} superOver={paper === "superOver"} />);
        }
      });
    } else if (paper === "places") {
      for (const group of here) nodes.push(<RaceSheet key={`places-${group.id}`} {...common} game={game} group={group} />);
    } else if (paper === "stage") {
      for (const group of here.length ? here : [undefined]) nodes.push(<StageSheet key={`stage-${group?.id}`} {...common} game={game} group={group} />);
    } else if (paper === "teams") {
      const teams = here.flatMap((group) => group.participants.map((team) => ({ group, team })));
      for (const { group, team } of teams) nodes.push(<TeamSheet key={`team-${team.registration_id}`} {...common} game={game} group={group} team={team} />);
      const more = teams.length ? empty : Math.max(1, empty);
      for (let i = 0; i < more; i += 1) nodes.push(<TeamSheet key={`team-empty-${i}`} {...common} game={game} group={only} />);
    } else if (paper === "winners") {
      nodes.push(<WinnersSheet key="winners" {...common} games={[]} game={{ ...game, categories: groups }} />);
    }
  }
  return nodes;
}

/** Which matches get a paper. */
function WhichMatches({ groups, value, onChange }: { groups: PaperGroupRow[]; value: string; onChange: (value: string) => void }) {
  const t = useTranslations("papers");
  const locale = useLocale();
  const found = matchChoices<PaperMatchRow>(groups);
  if (found.all < 2) return null;
  const several = groups.length > 1;
  const lang = locale === "hi" ? "hi" : "en";
  return (
    <label className="block space-y-2">
      <span className="block text-[17px] font-bold">{t("which")}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={cn(INPUT, "min-h-12 font-semibold")}>
        <option value="all">{t("whichAll", { count: found.all })}</option>
        {found.open < found.all && <option value="open">{t("whichOpen", { count: found.open })}</option>}
        {found.days.length > 0 && (
          <optgroup label={t("whichDay")}>
            {found.days.map((d) => (
              <option key={d.value} value={d.value}>
                {t("whichCount", { name: formatDate(locale, d.day), count: d.count })}
              </option>
            ))}
          </optgroup>
        )}
        {found.rounds.length > 1 && (
          <optgroup label={t("whichRound")}>
            {found.rounds.map((r) => (
              <option key={r.value} value={r.value}>
                {t("whichCount", { name: pick(locale, r.label, r.label_hi) || t("round", { n: r.round }), count: r.count })}
              </option>
            ))}
          </optgroup>
        )}
        <optgroup label={t("whichOne")}>
          {groups.flatMap((g) =>
            g.matches
              .filter((m) => !m.is_bye)
              .map((m) => (
                <option key={printMatchKey(g.id, m.match_number)} value={`one:${printMatchKey(g.id, m.match_number)}`}>
                  {[
                    several && pickField(locale, g, "name"),
                    t("match", { n: m.match_number }),
                    (["a", "b"] as const).map((side) => sideText(lang, m, side).text || "?").join(" – "),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </option>
              )),
          )}
        </optgroup>
      </select>
    </label>
  );
}

/** Spec 081: the papers of one game. Nothing is ticked before somebody ticks it. */
export function GamePapers({ game, view }: { game: FestivalDetail["modules"][number]; view: PapersView }) {
  const t = useTranslations("papers");
  const locale = useLocale();
  const { slug } = useEventDesk();
  const [which, setWhich] = React.useState("all");
  const [empty, setEmpty] = React.useState(0);

  const { categories } = game;
  const chosen = categories.find((c) => c.id === view.group);
  const shown = chosen ? [chosen] : categories;
  const offered = papersOf({ ...game, categories: shown });
  const ticks = view.tick.filter((p) => offered.includes(p));
  // Only the code needs nothing from the server.
  const pack = usePack(ticks.some((p) => p !== "code") ? { doc_type: "all", module_id: [game.id] } : null);
  const row = pack.data?.modules[0];
  const groups = (row?.categories ?? []).filter((g) => !chosen || g.id === chosen.id);
  const go = (to: Partial<PapersView>) => keepInAddress(papersHref(slug, { game: game.slug, group: chosen?.id, tick: ticks, ...to }));
  const needsRows = ticks.some((p) => p !== "code");

  const options = (
    <>
      {categories.length > 1 && (
        <Pick
          label={t("group")}
          value={chosen?.id ?? ""}
          onChange={(group) => {
            setWhich("all");
            go({ group });
          }}
          options={[{ value: "", text: t("allGroups", { count: categories.length }) }, ...categories.map((c) => ({ value: c.id, text: pickField(locale, c, "name") }))]}
        />
      )}
      <ul className="divide-y divide-border border-y border-border">
        {offered.map((p) => (
          <TickRow
            key={p}
            title={t(`paper.${p}`)}
            on={ticks.includes(p)}
            onChange={(on) => go({ tick: offered.filter((x) => (x === p ? on : ticks.includes(x))) })}
          >
            {t(`paperSub.${p}`)}
          </TickRow>
        ))}
      </ul>
      {ticks.some((p) => PER_MATCH.has(p)) && row && <WhichMatches groups={groups} value={which} onChange={setWhich} />}
      {ticks.some((p) => HAS_EMPTY.has(p)) && (
        <div className="flex items-center gap-3">
          <p className="min-w-0 flex-1">
            <span className="block text-[17px] font-bold">{t("empty")}</span>
            <span className="block text-muted-foreground">{t("emptySub")}</span>
          </p>
          <Do aria-label={t("fewer")} disabled={empty === 0} onClick={() => setEmpty((n) => Math.max(0, n - 1))} className="w-12 shrink-0 px-0" icon={Minus}>
            {null}
          </Do>
          <span className="min-w-7 text-center text-xl font-bold tabular-nums" aria-live="polite">
            {empty}
          </span>
          <Do aria-label={t("more")} disabled={empty >= MOST_EMPTY} onClick={() => setEmpty((n) => Math.min(MOST_EMPTY, n + 1))} className="w-12 shrink-0 px-0" icon={Plus}>
            {null}
          </Do>
        </div>
      )}
      {needsRows && <UncheckedPeopleNote slug={slug} />}
    </>
  );
  return (
    <PrintFrame title={pickField(locale, game, "name")} sub={t("ofGame")} options={options} pack={needsRows ? pack : undefined} chosen={ticks.length > 0}>
      {(common) => (
        <>
          {row && <Sheets common={common} game={row} groups={groups} ticks={ticks} which={which} empty={empty} />}
          {ticks.includes("code") && (
            <CodeSheets
              {...common}
              codes={[{ kind: chosen ? groupKind(game, chosen) : gameKind(game), slug: game.slug, name: game, group: chosen }]}
            />
          )}
        </>
      )}
    </PrintFrame>
  );
}
