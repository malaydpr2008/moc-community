"use client";

import { WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useNames } from "@/components/domain/control/bits";
import type { Control } from "@/components/domain/control/use-control";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import type { ShownAction } from "@/lib/control";
import { cn } from "@/lib/utils";

/** No internet, an old copy, and taps the server could not accept, with the reason in plain words. */
export function ControlNotes({ control, trouble }: { control: Control; trouble?: string | null }) {
  const t = useTranslations("control");
  const names = useNames();
  return (
    <>
      {control.problem && (
        <div role="alert" className={cn(PROBLEM, "flex items-start gap-2.5")}>
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <p>
            {control.problem === "offline" && control.copyOf
              ? t("offlineCopy", { time: names.time(control.copyOf) })
              : t(`problem.${control.problem}`)}{" "}
            {control.problem !== "denied" && (
              <button type="button" onClick={() => void control.reload()} className="min-h-12 font-bold underline">
                {t("tryAgain")}
              </button>
            )}
          </p>
        </div>
      )}
      {trouble && (
        <p role="alert" className={PROBLEM}>
          {t(`trouble.${trouble}`)}
        </p>
      )}
      {control.refused.map((r) => (
        <div key={r.id} role="alert" className={cn(PROBLEM, "space-y-2")}>
          <p>
            <span className="block break-words">{t("notSaved", { what: r.what })}</span>
            <span className="font-normal">{t(t.has(`refused.${r.code}`) ? `refused.${r.code}` : "refused.other")}</span>
          </p>
          <button type="button" onClick={() => void control.dismiss(r.id)} className={cn(BUTTON, LINE, "min-h-12 text-foreground")}>
            {t("ok")}
          </button>
        </div>
      ))}
    </>
  );
}

/** What was done last, the newest first, each with Undo while it can be taken back. */
export function LastActions({ actions, onUndo }: { actions: ShownAction[]; onUndo: (action: ShownAction) => void }) {
  const t = useTranslations("control");
  const names = useNames();
  return (
    <ul className="divide-y divide-border">
      {actions.map((a) => (
        <li key={a.id} className="flex items-center gap-3 py-2.5">
          <span className="min-w-0 flex-1">
            <span className={cn("block break-words", a.undone && "text-muted-foreground line-through")}>
              {t(`did.${a.kind}`, { what: a.label, minutes: Math.abs(Number(a.data.minutes ?? 0)) })}
            </span>
            <span className="block break-words text-muted-foreground">
              {[names.time(a.at), a.who, a.waiting ? t("waitsToSend") : "", a.undone ? t("takenBack") : ""].filter(Boolean).join(" · ")}
            </span>
          </span>
          {!a.undone && a.kind !== "CALL_BOTH" && (
            <button
              type="button"
              onClick={() => onUndo(a)}
              aria-label={`${t("undo")}: ${a.label}`}
              className={cn(BUTTON, LINE, "min-h-12 shrink-0")}
            >
              {t("undo")}
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}
