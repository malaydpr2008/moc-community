"use client";

import * as React from "react";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { personPath } from "@/components/domain/event-site/participants-page";
import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { ParticipantSheet } from "@/components/domain/events/participant-sheet";
import { PlainList, PlainRow } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { sortPeople, teamsOf, type SheetPerson } from "@/lib/events/participant-people";
import { pickField } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";

/** Who takes part in one category (spec 038). Staff who may edit entries get the full list instead. */
export function GamePeople({
  slug,
  moduleSlug,
  categoryId,
  onCount,
}: {
  slug: string;
  moduleSlug: string;
  categoryId: string;
  /** Entries of the category, and whether its draw is made. */
  onCount: (counts: { entries: number; locked: boolean }) => void;
}) {
  const t = useTranslations("people038");
  const locale = useLocale();
  const { data, people, state, reload } = useParticipantList(slug);

  const rows = React.useMemo(
    () =>
      sortPeople(
        people.filter((p) => p.entries.some((e) => e.categoryId === categoryId)),
        locale,
      ),
    [people, categoryId, locale],
  );

  const teams = React.useMemo(
    () => teamsOf(data?.rows ?? [], people, categoryId, locale),
    [data, people, categoryId, locale],
  );

  React.useEffect(() => {
    if (!data) return;
    if (teams.length > 0) {
      onCount({ entries: teams.length, locked: teams.every((team) => team.isLocked) });
      return;
    }
    const entries = new Map(
      rows.flatMap((p) =>
        p.entries.filter((e) => e.categoryId === categoryId).map((e) => [e.registrationId, e.row] as const),
      ),
    );
    onCount({
      entries: entries.size,
      locked: entries.size > 0 && [...entries.values()].every((r) => r.is_locked_for_draw),
    });
  }, [data, rows, teams, categoryId, onCount]);

  if (!data) {
    return state === "error" ? (
      <div className="space-y-3">
        <p role="alert">{t("loadError")}</p>
        <Button type="button" variant="outline" onClick={reload}>
          {t("tryAgain")}
        </Button>
      </div>
    ) : (
      <LoadingBox className="h-40 rounded-xl bg-secondary" />
    );
  }

  if (data.can_direct_edit) {
    return (
      <ParticipantSheet
        festivalSlug={slug}
        moduleSlug={moduleSlug}
        categoryId={categoryId}
        showActivityFilter={false}
        showCategoryFilter={false}
        hideStatusBanner
        onCountsChange={(c) =>
          onCount({ entries: c.total_rows, locked: c.locked_rows > 0 && c.unlocked_rows === 0 })
        }
      />
    );
  }

  const personRow = (p: SheetPerson, inTeam: boolean) => {
    const entry = p.entries.find((e) => e.categoryId === categoryId);
    const mates = inTeam ? "" : entry?.mates.map((m) => pickField(locale, m, "name")).join(", ");
    const title = (
      <>
        {pickField(locale, p, "name")}
        {p.isMe && <span className="ml-2 text-base text-primary">{t("you")}</span>}
      </>
    );
    const lines = (
      <>
        <span className="block">{pickField(locale, p, "village")}</span>
        {mates && <span className="block">{t("with", { names: mates })}</span>}
        {entry?.row.needs_partner && <span className="block">{t("needsPartner")}</span>}
      </>
    );
    const href = personPath(slug, p);
    return href ? (
      <PlainRow key={p.key} href={href} title={title}>
        {lines}
      </PlainRow>
    ) : (
      <li key={p.key} className="py-2">
        <span className="block text-[17px] font-semibold leading-6">{title}</span>
        <span className="block text-muted-foreground">{lines}</span>
      </li>
    );
  };

  if (teams.length > 0) {
    return (
      <div>
        {state === "offline" && <p role="status">{t("offline")}</p>}
        <ul className="divide-y divide-border border-y border-border">
          {teams.map((team) => {
            const heading = (
              <span className="min-w-0 flex-1">
                <span className="block break-words text-[17px] font-semibold leading-6">
                  {pickField(locale, team, "name")}
                  {team.isMine && <span className="ml-2 text-base text-primary">{t("yourTeam")}</span>}
                </span>
                <span className="block text-muted-foreground">{t("teamPlayers", { count: team.people.length })}</span>
              </span>
            );
            return (
              <li key={team.registrationId}>
                {team.people.length === 0 ? (
                  <div className="flex min-h-14 items-center py-2">{heading}</div>
                ) : (
                  <details className="group" open={team.isMine}>
                    <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2 py-2 [&::-webkit-details-marker]:hidden">
                      {heading}
                      <ChevronDown aria-hidden className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" />
                    </summary>
                    <div className="pb-3 pl-4">
                      <PlainList>{team.people.map((p) => personRow(p, true))}</PlainList>
                    </div>
                  </details>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  if (rows.length === 0) return <p className="text-muted-foreground">{t("nobodyYet")}</p>;

  return (
    <div>
      {state === "offline" && <p role="status">{t("offline")}</p>}
      <PlainList>{rows.map((p) => personRow(p, false))}</PlainList>
    </div>
  );
}
