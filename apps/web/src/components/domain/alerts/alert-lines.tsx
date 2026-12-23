"use client";

import type { MyAlert } from "@moc-community/api-client";
import { ChevronRight } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { BUTTON } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { timeInWords } from "@/lib/events/event-home";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const CARD = "rounded-xl border border-border bg-background p-3.5";

/** The words of one line, in the language of the page. */
export function useAlertWords() {
  const t = useTranslations("alerts");
  const tTask = useTranslations("volunteer.task");
  const tControl = useTranslations("volunteers.control");
  const locale = useLocale();
  const match = (a: MyAlert) =>
    a.side_a || a.side_b
      ? t("versus", { a: sideName(a.side_a, locale) || t("notKnown"), b: sideName(a.side_b, locale) || t("notKnown") })
      : pickField(locale, a, "game");
  const where = (a: MyAlert) =>
    [pickField(locale, a, "game"), pickField(locale, a, "place"), a.at ? timeInWords(locale, a.at) : ""].filter(Boolean).join(" · ");
  const words = (a: MyAlert) =>
    a.words
      .map((w) => (a.kind === "CONTROLS" ? (tControl.has(w) ? tControl(w) : "") : tTask.has(w) ? tTask(w) : ""))
      .filter(Boolean)
      .join(", ");
  const title = (a: MyAlert) => t(`kind.${a.kind}`, { count: a.count });
  const about = (a: MyAlert) => {
    if (a.kind === "IN_TEAM" || a.kind === "CONTROLS") return words(a);
    if (a.kind === "NEWS_POSTED") return pickField(locale, a, "text");
    return "";
  };
  return { t, match, where, title, about };
}

export function AlertLines({ items, onGo }: { items: readonly MyAlert[]; onGo: () => void }) {
  const { t, match, where, title, about } = useAlertWords();
  return (
    <ul className="space-y-2.5">
      {items.map((a) => {
        const isMatch = a.kind.startsWith("SCORE_") || a.kind.startsWith("PLAY_");
        const tag = a.practice && (
          <span className="ml-2 inline-block rounded-md bg-secondary px-2 text-base font-semibold">{t("practice")}</span>
        );
        if (a.kind === "SCORE_NOW") {
          return (
            <li key={a.id} className={cn(CARD, "space-y-3 border-2 border-primary")}>
              <p>
                <span className="block font-bold text-primary">
                  {title(a)}
                  {tag}
                </span>
                <strong className="block break-words text-xl leading-7">{match(a)}</strong>
                <span className="block text-muted-foreground">{where(a)}</span>
              </p>
              <Link
                href={a.url}
                onClick={onGo}
                aria-label={`${t("scoreNow")}: ${match(a)}`}
                className={cn(BUTTON, "w-full bg-primary text-primary-foreground hover:opacity-90")}
              >
                {t("scoreNow")}
              </Link>
            </li>
          );
        }
        return (
          <li key={a.id}>
            <Link
              href={a.url}
              onClick={onGo}
              className={cn(
                CARD,
                "flex min-h-16 items-center gap-2 hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              )}
            >
              <span className="min-w-0 flex-1">
                <span className={cn("block break-words", isMatch ? "text-muted-foreground" : "text-[17px] font-bold leading-6")}>
                  {title(a)}
                  {tag}
                </span>
                {isMatch && (
                  <>
                    <strong className="block break-words text-[17px] leading-6">{match(a)}</strong>
                    <span className="block text-muted-foreground">{where(a)}</span>
                  </>
                )}
                {about(a) && <span className="block break-words text-muted-foreground">{about(a)}</span>}
              </span>
              <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
