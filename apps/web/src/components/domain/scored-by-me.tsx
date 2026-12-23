"use client";

import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { timeInWords } from "@/lib/events/event-home";
import { leadsEvent } from "@/lib/leads";
import { pickField } from "@/lib/pick";

/** After Finish: the scorer's own name, which the event admins see too, and the way back (spec 057). */
export function ScoredByMe({ at, match }: { at: string | null; match?: { festival_id?: string; festival_slug?: string } }) {
  const t = useTranslations("finalScore");
  const tScorer = useTranslations("scorer");
  const locale = useLocale();
  const { session } = useAuth();
  const back = match?.festival_slug && leadsEvent(session, match.festival_id) ? match.festival_slug : "";
  return (
    <div className="space-y-1">
      {at && session.profile && (
        <p className="text-[13px] leading-[18px] text-muted-foreground">
          {t("byMe", { name: pickField(locale, session.profile, "full_name"), time: timeInWords(locale, at) })}
        </p>
      )}
      {back ? (
        <Link
          href={`/work/events/${back}/control#matches`}
          className="mt-3 inline-flex min-h-14 w-full items-center justify-center rounded-xl bg-primary px-4 text-lg font-bold text-primary-foreground"
        >
          {tScorer("toMatches")}
        </Link>
      ) : (
        <p className="text-base text-muted-foreground">{t("somethingWrong")}</p>
      )}
    </div>
  );
}
