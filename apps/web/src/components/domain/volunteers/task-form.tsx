"use client";

import type { GiveTask, VolunteerList, VolunteerPerson } from "@moc-community/api-client";
import { Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Choice, H2 } from "@/components/domain/control/bits";
import { BUTTON } from "@/components/domain/news/bits";
import { halfDays } from "@/lib/events/volunteers";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

export const upperFirst = (text: string) => text.charAt(0).toLocaleUpperCase() + text.slice(1);

/** A judge gives marks for some hours: what and when, in one step (ADR 0016). */
export function TaskForm({
  person,
  data,
  busy,
  onGive,
}: {
  person: VolunteerPerson;
  data: VolunteerList;
  busy: boolean;
  onGive: (task: Omit<GiveTask, "id">, said: string) => void;
}) {
  const t = useTranslations("volunteers");
  const tTask = useTranslations("volunteer");
  const locale = useLocale();
  const [game, setGame] = React.useState("");
  const [when, setWhen] = React.useState("ALL");
  const days = halfDays(data.start_date, data.days, locale);
  const place = data.games.find((g) => g.id === game);
  const where = place ? pickField(locale, place, "name") : t("wholeEvent");
  const name = pickField(locale, person, "name");
  return (
    <div className="space-y-4 border-t border-border pt-3">
      <p className="text-muted-foreground">{t("judgeAbout")}</p>
      <div className="space-y-2">
        <h4 className={H2}>{t("where")}</h4>
        <Choice
          label={t("where")}
          value={game}
          onPick={setGame}
          options={[
            { value: "", text: t("wholeEvent") },
            ...data.games.map((g) => ({ value: g.id, text: pickField(locale, g, "name") })),
          ]}
        />
      </div>
      <div className="space-y-2">
        <h4 className={H2}>{t("when")}</h4>
        <Choice
          label={t("when")}
          columns={2}
          value={when}
          onPick={setWhen}
          options={[{ value: "ALL", text: t("allDays") }, ...days.map((h) => ({ value: h.key, text: tTask(h.part, { day: h.day }) }))]}
        />
      </div>
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          onGive(
            { role: "JUDGE", module_id: game || null, half_day: when },
            t("taskGiven", { name, role: t("role.JUDGE"), place: where }),
          )
        }
        className={cn(BUTTON, "min-h-15 w-full bg-primary py-2 text-primary-foreground hover:bg-primary-strong")}
      >
        <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
        {t("giveAs", { role: t("role.JUDGE") })}
      </button>
      <p className="text-muted-foreground">{t("taskHint")}</p>
    </div>
  );
}
