"use client";

import type { GiveTask, VolunteerList, VolunteerPerson, VolunteerRole } from "@moc-community/api-client";
import { Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Choice, H2 } from "@/components/domain/control/bits";
import { BUTTON } from "@/components/domain/news/bits";
import { halfDays, roleFor } from "@/lib/events/volunteers";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

export const upperFirst = (text: string) => text.charAt(0).toLocaleUpperCase() + text.slice(1);
const ROLES: VolunteerRole[] = ["SCORER", "MATCH_STARTER", "JUDGE", "EDITOR"];

/** Task, where and when: approve somebody and give them their place in one step (ADR 0016). */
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
  const [role, setRole] = React.useState<VolunteerRole>(roleFor(person.tasks));
  const [game, setGame] = React.useState("");
  const [when, setWhen] = React.useState("ALL");
  const days = halfDays(data.start_date, data.days, locale);
  const place = data.games.find((g) => g.id === game);
  const where = place ? pickField(locale, place, "name") : t("wholeEvent");
  const name = pickField(locale, person, "name");
  // News is about the whole event.
  const anywhere = role === "EDITOR";
  return (
    <div className="space-y-4 border-t border-border pt-3">
      <div className="space-y-2">
        <h4 className={H2}>{t("task")}</h4>
        <Choice label={t("task")} columns={2} value={role} onPick={setRole} options={ROLES.map((r) => ({ value: r, text: upperFirst(t(`role.${r}`)) }))} />
        <p className="text-muted-foreground">{t(`roleAbout.${role}`)}</p>
      </div>
      {!anywhere && (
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
      )}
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
            { role, module_id: anywhere || !game ? null : game, half_day: when },
            t("taskGiven", { name, role: t(`role.${role}`), place: anywhere ? t("wholeEvent") : where }),
          )
        }
        className={cn(BUTTON, "min-h-15 w-full bg-primary py-2 text-primary-foreground hover:bg-primary-strong")}
      >
        <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
        {t(person.status === "APPROVED" ? "giveAs" : "approveAs", { role: t(`role.${role}`) })}
      </button>
      <p className="text-muted-foreground">{t("taskHint")}</p>
    </div>
  );
}
