"use client";

import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { timeInWords } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";

/** After Finish: the scorer's own name, which the event admins see too, and the way back (spec 057). */
export function ScoredByMe({ at }: { at: string | null }) {
  const t = useTranslations("finalScore");
  const locale = useLocale();
  const { session } = useAuth();
  return (
    <div className="space-y-1">
      {at && session.profile && (
        <p className="text-[13px] leading-[18px] text-muted-foreground">
          {t("byMe", { name: pickField(locale, session.profile, "full_name"), time: timeInWords(locale, at) })}
        </p>
      )}
      <p className="text-base text-muted-foreground">{t("somethingWrong")}</p>
    </div>
  );
}
