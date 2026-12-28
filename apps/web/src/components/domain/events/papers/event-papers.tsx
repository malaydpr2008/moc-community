"use client";

import type { FestivalDetail } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Pick, SOFT } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { CodeSheets, type CodeOf } from "@/components/domain/events/papers/code-sheets";
import { EntryForm } from "@/components/domain/events/papers/entry-form";
import { keepInAddress, PrintFrame, TickRow, usePack } from "@/components/domain/events/papers/print-frame";
import { ScheduleSheet } from "@/components/domain/events/papers/schedule-sheet";
import { UncheckedPeopleNote } from "@/components/domain/events/papers/unchecked-people-note";
import { WinnersSheet } from "@/components/domain/events/papers/winners-sheet";
import { formatDate } from "@/lib/events/dates";
import { scheduleDays } from "@/lib/events/paper-kit";
import { gameKind, groupKind, papersHref, type EventPaper, type PapersView } from "@/lib/events/papers";
import { pickField } from "@/lib/pick";

type Games = FestivalDetail["modules"];

function SchedulePapers() {
  const t = useTranslations("papers");
  const locale = useLocale();
  const pack = usePack({ doc_type: "schedule" });
  const [day, setDay] = React.useState("");
  const rows = pack.data?.schedule ?? [];
  const days = scheduleDays(rows).map((d) => d.day);
  return (
    <PrintFrame
      title={t("row.schedule")}
      sub={t("rowSub.schedule")}
      pack={pack}
      chosen
      options={
        days.length > 1 && (
          <Pick
            label={t("whichDay")}
            value={day}
            onChange={setDay}
            options={[{ value: "", text: t("allDays") }, ...days.map((d) => ({ value: d || "open", text: d ? formatDate(locale, d) : t("noTime") }))]}
          />
        )
      }
    >
      {(common) => <ScheduleSheet {...common} rows={rows} day={day} />}
    </PrintFrame>
  );
}

function WinnersPapers() {
  const t = useTranslations("papers");
  const { slug } = useEventDesk();
  const pack = usePack({ doc_type: "winners" });
  return (
    <PrintFrame title={t("row.winners")} sub={t("rowSub.winners")} pack={pack} chosen options={<UncheckedPeopleNote slug={slug} />}>
      {(common) => <WinnersSheet {...common} games={pack.data?.modules ?? []} />}
    </PrintFrame>
  );
}

const ONLY_EVENT = "-";

/** Each game and each programme has a code of its own, the event has one, and each group can have one. */
function CodePapers({ games, view }: { games: Games; view: PapersView }) {
  const t = useTranslations("papers");
  const locale = useLocale();
  const { slug, festival } = useEventDesk();
  const [small, setSmall] = React.useState(false);
  const [groupsToo, setGroupsToo] = React.useState(false);
  if (!festival) return null;

  const which = view.game === ONLY_EVENT || games.some((g) => g.slug === view.game) ? view.game : "";
  const chosen = which ? games.filter((g) => g.slug === which) : games;
  const codes: CodeOf[] = [
    ...(which === "" || which === ONLY_EVENT ? [{ kind: "event" as const, name: { name: festival.title, name_hi: festival.title_hi } }] : []),
    ...chosen.flatMap((game): CodeOf[] => [
      { kind: gameKind(game), slug: game.slug, name: game },
      ...(groupsToo && game.categories.length > 1
        ? game.categories.map((group) => ({ kind: groupKind(game, group), slug: game.slug, name: game, group }))
        : []),
    ]),
  ];
  return (
    <PrintFrame
      title={t("row.codes")}
      sub={t("rowSub.codes")}
      chosen
      options={
        <>
          {!festival.is_published && <p className={SOFT}>{t("codesHidden")}</p>}
          <Pick
            label={t("codesWhich")}
            value={which}
            onChange={(game) => keepInAddress(papersHref(slug, { paper: "codes", game }))}
            options={[
              { value: "", text: t("codesAll", { count: games.length }) },
              { value: ONLY_EVENT, text: t("codesEvent") },
              ...games.map((g) => ({ value: g.slug ?? "", text: pickField(locale, g, "name") })),
            ]}
          />
          <fieldset className="space-y-2">
            <legend className="text-[17px] font-bold">{t("codesSize")}</legend>
            <div className="grid grid-cols-2 gap-2">
              {[false, true].map((s) => (
                <Do key={String(s)} look={s === small ? "dark" : "line"} aria-pressed={s === small} onClick={() => setSmall(s)}>
                  {t(s ? "codesSmall" : "codesLarge")}
                </Do>
              ))}
            </div>
          </fieldset>
          {chosen.some((g) => g.categories.length > 1) && (
            <ul>
              <TickRow on={groupsToo} onChange={setGroupsToo} title={t("codesGroups")}>
                {t("codesGroupsSub")}
              </TickRow>
            </ul>
          )}
        </>
      }
    >
      {(common) => <CodeSheets {...common} codes={codes} small={small} />}
    </PrintFrame>
  );
}

/** Spec 081: one paper for the whole event. */
export function EventPapers({ paper, view }: { paper: EventPaper; view: PapersView }) {
  const t = useTranslations("papers");
  const { festival } = useEventDesk();
  const games = festival?.modules ?? [];
  if (paper === "schedule") return <SchedulePapers />;
  if (paper === "winners") return <WinnersPapers />;
  if (paper === "codes") return <CodePapers games={games} view={view} />;
  return (
    <PrintFrame title={t(`row.${paper}`)} sub={t(`rowSub.${paper}`)} chosen>
      {(common) => <EntryForm {...common} games={games} late={paper === "late"} />}
    </PrintFrame>
  );
}
