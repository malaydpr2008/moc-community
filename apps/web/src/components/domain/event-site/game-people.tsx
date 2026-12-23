"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";

import { personPath } from "@/components/domain/event-site/participants-page";
import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { ParticipantSheet } from "@/components/domain/events/participant-sheet";
import { PlainList, PlainRow } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { sortPeople } from "@/lib/events/participant-people";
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

  React.useEffect(() => {
    if (!data) return;
    const entries = new Map(
      rows.flatMap((p) =>
        p.entries.filter((e) => e.categoryId === categoryId).map((e) => [e.registrationId, e.row] as const),
      ),
    );
    onCount({
      entries: entries.size,
      locked: entries.size > 0 && [...entries.values()].every((r) => r.is_locked_for_draw),
    });
  }, [data, rows, categoryId, onCount]);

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

  if (rows.length === 0) return <p className="text-muted-foreground">{t("nobodyYet")}</p>;

  return (
    <div>
      {state === "offline" && <p role="status">{t("offline")}</p>}
      <PlainList>
        {rows.map((p) => {
          const entry = p.entries.find((e) => e.categoryId === categoryId);
          const mates = entry?.mates.map((m) => pickField(locale, m, "name")).join(", ");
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
        })}
      </PlainList>
    </div>
  );
}
