"use client";

import type { ControlItem, ControlPlace } from "@moc-community/api-client";
import { Bell, Play } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Choice, H2, Head, MAIN, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON } from "@/components/domain/news/bits";
import { canStartNow, type ShownBoard } from "@/lib/control";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Start something before its time. The plan of the others stays as it is. */
export function EarlyView({
  board,
  now,
  onBack,
  onStart,
}: {
  board: ShownBoard;
  now: number;
  onBack: () => void;
  onStart: (item: ControlItem, place: ControlPlace) => void;
}) {
  const t = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const list = canStartNow(board.places);
  const [chosen, setChosen] = React.useState<string | null>(null);
  const found = list.find((x) => x.item.id === chosen) ?? null;
  return (
    <div className="space-y-5">
      <Head title={t("startEarly")} sub={t("itIs", { time: names.time(new Date(now).toISOString()) })} onBack={onBack} />
      <section className="space-y-2">
        <h2 className={H2}>{t("whatStarts")}</h2>
        {list.length === 0 && <p className={SOFT}>{t("nothingToStart")}</p>}
        <Choice
          label={t("whatStarts")}
          columns={1}
          value={chosen}
          onPick={setChosen}
          options={list.map(({ item, place }) => ({
            value: item.id,
            text: names.item(item, place),
            sub: [
              item.kind === "MATCH" || item.kind === "PERFORMANCE" ? names.place(place) : "",
              item.planned_at ? t("planned", { time: names.time(item.planned_at) }) : t("noTime"),
              ...(item.also_playing ?? []).map((x) => t("alsoPlaying", { name: pickField(locale, x, "name"), place: pickField(locale, x, "place") })),
            ]
              .filter(Boolean)
              .join(" · "),
          }))}
        />
      </section>
      {found && (
        <>
          <button
            type="button"
            onClick={() => onStart(found.item, found.place)}
            className={cn(BUTTON, MAIN, "min-h-17 w-full text-[19px]")}
          >
            <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("startNow")}
          </button>
          {found.item.kind === "MATCH" && (
            <p className={cn(SOFT, "flex items-start gap-2.5")}>
              <Bell className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
              {t("startTells")}
            </p>
          )}
        </>
      )}
    </div>
  );
}
