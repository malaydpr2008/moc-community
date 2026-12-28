"use client";

import type { CategoryWinners } from "@moc-community/api-client";
import { Medal, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Go, Nothing, OpenRow, PageHead, PART, Rows } from "@/components/domain/event-desk/bits";
import { useEventDesk, type DeskGroupRow } from "@/components/domain/event-desk/use-event-desk";
import { orOffline } from "@/lib/connection";
import { gameHref, gamesWithPlaces } from "@/lib/event-desk";
import { fetchFestivalWinners } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { byRank } from "@/lib/places";

/** All games that nobody counts, on one page: who came first, second and third (spec 081). */
export function WinnersPage() {
  const t = useTranslations("places.page");
  const locale = useLocale();
  const { slug, festival, groups, may } = useEventDesk();
  const [winners, setWinners] = React.useState<CategoryWinners[]>([]);
  React.useEffect(() => {
    let here = true;
    void orOffline(fetchFestivalWinners(slug)).then((res) => {
      if (here && res.ok && res.data) setWinners(res.data);
    });
    return () => {
      here = false;
    };
  }, [slug, groups]);
  if (!festival) return null;

  const { open, done, stage, empty } = gamesWithPlaces(groups);
  const title = (g: DeskGroupRow) => [pickField(locale, g, "module_name"), pickField(locale, g, "name")].filter(Boolean).join(" · ");
  const who = (g: DeskGroupRow) => {
    const places = winners.find((w) => w.category_id === g.id)?.places ?? [];
    const rows = places.map((p) => ({ id: p.registration_id, rank: p.rank }));
    const name = (id: string) => places.find((p) => p.registration_id === id)?.name ?? "";
    return byRank(rows, name).map((x) => `${x.rank} ${x.names.join(", ")}`).join("  ");
  };
  const list = (key: "open" | "done" | "stage", found: readonly DeskGroupRow[]) =>
    found.length > 0 && (
      <section key={key}>
        <h2 className={PART}>{t(key, { count: found.length })}</h2>
        {key === "stage" && <p className="text-muted-foreground">{t("stageHint")}</p>}
        <Rows>
          {found.map((g) => (
            <OpenRow key={g.id} href={gameHref(slug, g.module_slug, "winners", g.id)} title={title(g)}>
              {(key === "done" && who(g)) || t("entries", { count: g.entries })}
            </OpenRow>
          ))}
        </Rows>
      </section>
    );
  return (
    <div className="space-y-6">
      <PageHead title={t("title")} sub={t("sub")}>
        {may.manage && (
          <Go href={`/work/events/${slug}/awards`} icon={Medal}>
            {t("awards")}
          </Go>
        )}
        <Go href={`/events/${slug}/winners`} icon={Trophy}>
          {t("public")}
        </Go>
      </PageHead>
      {list("open", open)}
      {list("done", done)}
      {list("stage", stage)}
      {open.length + done.length + stage.length === 0 && <Nothing>{t("none")}</Nothing>}
      {empty.length > 0 && (
        <p className="break-words text-muted-foreground">{t("empty", { names: empty.map(title).join(", ") })}</p>
      )}
    </div>
  );
}
