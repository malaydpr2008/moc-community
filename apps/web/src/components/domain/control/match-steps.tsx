"use client";

import type { ControlLastStep, ControlStep } from "@moc-community/api-client";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { stepWords } from "@/lib/control-matches";
import { COMMUNITY_TIME_ZONE, todayIso } from "@/lib/events/dates";
import { timeInWords } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const LATE_MS = 60_000;
/** The owner wants this line very small (spec 057, story 5); the button around it stays large. */
const TINY = "text-[13px] leading-[18px] text-muted-foreground";

function useStepText(): (step: ControlStep | ControlLastStep) => string {
  const t = useTranslations("control.step");
  const locale = useLocale();
  return (step) => {
    const when = (iso: string) => {
      const at = new Date(iso);
      if (todayIso(at) === todayIso()) return timeInWords(locale, iso);
      const day = new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
        day: "numeric",
        month: "short",
        timeZone: COMMUNITY_TIME_ZONE,
      }).format(at);
      return `${day}, ${timeInWords(locale, iso)}`;
    };
    const name = (who: ControlStep["who"]) => (who ? pickField(locale, who, "name") : t("somebody"));
    const { key, scorer } = stepWords(step);
    let text = t(key, { name: name(step.who), scorer: scorer ? name(scorer) : step.note, time: when(step.made_at) });
    // A reason is what a person typed; the other notes are already in the sentence.
    if (step.note && step.note !== "NAMES" && ["FINISH", "BOTH", "TWO", "CORRECT"].includes(key)) text = t("reason", { step: text, reason: step.note });
    const late = Date.parse(step.came_at) - Date.parse(step.made_at) > LATE_MS;
    return late ? t("arrived", { step: text, time: when(step.came_at) }) : text;
  };
}

/** Who moved the match last, and when. */
export function LastStep({ last, waiting = false }: { last: ControlLastStep | null; waiting?: boolean }) {
  const t = useTranslations("control.step");
  const text = useStepText();
  if (!last && !waiting) return null;
  return <p className={cn(TINY, "break-words")}>{waiting ? t("waiting") : last && text(last)}</p>;
}

/** The same, and on a tap all steps. */
export function MatchSteps({
  slug,
  about,
  last,
  steps,
  waiting = false,
}: {
  slug: string;
  about: string;
  last: ControlLastStep | null;
  steps: readonly ControlStep[];
  waiting?: boolean;
}) {
  const t = useTranslations("control.step");
  const text = useStepText();
  const { session } = useAuth();
  const [open, setOpen] = React.useState(false);
  if (!last && !steps.length && !waiting) return null;
  return (
    <div className="border-t border-border">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex min-h-12 w-full items-center gap-2 py-1 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className={cn(TINY, "min-w-0 flex-1 break-words")}>{waiting ? t("waiting") : last ? text(last) : t("all")}</span>
        <span className="sr-only">{`${t("all")}: ${about}`}</span>
        <ChevronDown className={cn("h-4 w-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} aria-hidden="true" />
      </button>
      {open && (
        <ol className={cn(TINY, "space-y-1 pb-2")}>
          {steps.map((s, i) => (
            <li key={`${s.kind}${s.made_at}${i}`} className="break-words">
              {text(s)}
            </li>
          ))}
          {session.is_global_admin && (
            <li>
              <Link href={`/work/events/${slug}/roles`} className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4">
                {t("admins")}
              </Link>
            </li>
          )}
        </ol>
      )}
    </div>
  );
}
