"use client";

import type { LevelSides as Level } from "@moc-community/api-client";
import { Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE } from "@/components/domain/news/bits";
import { orOffline, plainError } from "@/lib/connection";
import { drawAction } from "@/lib/events/api";
import { namesTogether } from "@/lib/places";
import { cn } from "@/lib/utils";

/** The groups are done, but some are level on everything, and a name must not decide who goes on
 * (spec 081). The organizers draw lots or let them play once more, and say here who is ahead. */
export function LevelSides({
  categoryId,
  level,
  onSaved,
}: {
  categoryId: string;
  level: readonly Level[];
  /** Saved, or somebody else was faster: the page reads the draw again. */
  onSaved: () => Promise<void> | void;
}) {
  const t = useTranslations("levelSides");
  const locale = useLocale();
  const [busy, setBusy] = React.useState(false);
  const [trouble, setTrouble] = React.useState<string | null>(null);
  if (!level.length) return null;

  const say = async (part: Level, entry: string | null) => {
    setBusy(true);
    const res = await orOffline(
      drawAction(categoryId, "ahead", {
        letter: part.letter,
        registration_id: entry,
        shown: part.chosen.map((row) => row.registration_id),
      }),
    );
    setTrouble(res.ok ? null : res.status === 409 ? t("changed") : (plainError(res) ?? t("failed")));
    if (res.status !== 0) await onSaved();
    setBusy(false);
  };

  return (
    <div className="space-y-2.5">
      {level.map((part) => {
        const rows = [...part.chosen, ...part.open].map((row) => ({
          id: row.registration_id,
          name: row.display_name,
        }));
        const open = rows.slice(part.chosen.length);
        const names = namesTogether(locale, rows.map((row) => row.name).sort((a, b) => a.localeCompare(b, locale)));
        return (
          <div key={rows.map((row) => row.id).sort().join()} className="space-y-2.5 rounded-xl bg-secondary p-3.5">
            <p className="break-words font-semibold">{t("who", { letter: part.letter, names })}</p>
            {part.chosen.length > 0 && (
              <ul className="space-y-1">
                {rows.slice(0, part.chosen.length).map((row, i) => (
                  <li key={row.id} className="flex items-start gap-2 break-words">
                    <Check className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700 dark:text-emerald-400" strokeWidth={3} aria-hidden="true" />
                    {t(i ? "then" : "ahead", { name: row.name })}
                  </li>
                ))}
              </ul>
            )}
            {part.asks && (
              <>
                <p>{t(part.chosen.length ? "next" : "ask")}</p>
                <div className="grid gap-2">
                  {open.map((row) => (
                    <button
                      key={row.id}
                      type="button"
                      disabled={busy}
                      onClick={() => void say(part, row.id)}
                      aria-label={t("ahead", { name: row.name })}
                      className={cn(BUTTON, LINE, "w-full break-words")}
                    >
                      {row.name}
                    </button>
                  ))}
                </div>
              </>
            )}
            {part.chosen.length > 0 && (
              <button type="button" disabled={busy} onClick={() => void say(part, null)} className={cn(BUTTON, LINE, "w-full")}>
                {t("again")}
              </button>
            )}
          </div>
        );
      })}
      {trouble && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 font-semibold text-destructive">
          {trouble}
        </p>
      )}
    </div>
  );
}
