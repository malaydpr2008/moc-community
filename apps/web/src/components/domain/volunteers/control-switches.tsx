"use client";

import type { VolunteerPerson } from "@moc-community/api-client";
import { useTranslations } from "next-intl";

import { Switch } from "@/components/ui/switch";
import { CONTROLS, switchState, type ControlName } from "@/lib/events/volunteers";
import { cn } from "@/lib/utils";

/** What a volunteer may do, one switch for each thing (spec 055, story 3). */
export function ControlSwitches({
  person,
  name,
  on,
  isOwner,
  lasting,
  busy,
  onSwitch,
}: {
  person: VolunteerPerson;
  name: string;
  on: readonly ControlName[];
  isOwner: boolean;
  /** What this admin gives stays for later events. */
  lasting: boolean;
  busy: boolean;
  onSwitch: (control: ControlName, value: boolean) => void;
}) {
  const t = useTranslations("volunteers");
  return (
    <div className="border-t border-border pt-1">
      <ul className="divide-y divide-border">
        {CONTROLS.map((control) => {
          const state = switchState(control, person, isOwner);
          if (state === "hidden") return null;
          const title = t(`control.${control}`);
          return (
            <li key={control}>
              <label className={cn("flex min-h-14 items-center justify-between gap-3 py-2.5", state === "open" && "cursor-pointer")}>
                <span className="min-w-0">
                  <span className="block break-words text-[17px] font-semibold leading-6">{title}</span>
                  <span className="block break-words text-muted-foreground">
                    {t(state === "locked" ? "ownerGave" : `controlAbout.${control}`)}
                  </span>
                </span>
                <Switch
                  checked={on.includes(control)}
                  disabled={busy || state === "locked"}
                  onCheckedChange={(value) => onSwitch(control, value)}
                  aria-label={`${title}: ${name}`}
                />
              </label>
            </li>
          );
        })}
      </ul>
      <p className="pt-1 text-muted-foreground">{t(lasting ? "staysOn" : "endsWithEvent")}</p>
    </div>
  );
}
