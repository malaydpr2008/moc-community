"use client";

import type { MyAlert } from "@moc-community/api-client";
import { ChevronRight, Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { askForMatch } from "@/lib/events/control-api";
import { timeInWords } from "@/lib/events/event-home";
import { dayOf } from "@/lib/live";
import { minutesUntil } from "@/lib/my-alerts";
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
      : [pickField(locale, a, "game"), a.item_id ? pickField(locale, a, "place") : ""].filter(Boolean).join(" · ");
  const where = (a: MyAlert) =>
    // Without sides the headline says game and group already.
    (a.side_a || a.side_b ? [pickField(locale, a, "game"), a.kind === "SCORERS" ? pickField(locale, a, "text") : "", pickField(locale, a, "place"), a.at ? timeInWords(locale, a.at) : ""] : [a.at ? timeInWords(locale, a.at) : ""]).filter(Boolean).join(" · ");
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

/** A match begins soon and has no scorer: one tap asks for it, without looking for it on a page. */
function CanScore({ alert: a, onAsked }: { alert: MyAlert; onAsked: () => Promise<void> }) {
  const { match, where, title } = useAlertWords();
  const t = useTranslations("volunteer.scoring");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const ask = async () => {
    setBusy(true);
    const res = await orOffline(askForMatch(a.event, String(a.item_id), true));
    const code = String(res.errorBody?.code ?? "");
    setProblem(res.ok ? "" : res.status === 0 ? "offline" : t.has(`problem.${code}`) ? code : "failed");
    if (res.status !== 0) await onAsked();
    setBusy(false);
  };
  return (
    <li className={cn(CARD, "space-y-3 border-2 border-foreground")}>
      <p>
        <span className="block font-bold">{title(a)}</span>
        <strong className="block break-words text-xl leading-7">{match(a)}</strong>
        <span className="block text-muted-foreground">{where(a)}</span>
      </p>
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`problem.${problem}`)}
        </p>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => void ask()}
        aria-label={`${t("iCan")}: ${match(a)}`}
        className={cn(BUTTON, LINE, "w-full")}
      >
        <Check className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("iCan")}
      </button>
    </li>
  );
}

/** What an event admin announced: come and watch, or come and play (spec 057, story 4). */
function StartingSoon({ items, onGo }: { items: readonly MyAlert[]; onGo: () => void }) {
  const { t, match } = useAlertWords();
  const locale = useLocale();
  const [now, setNow] = React.useState(() => Date.now());
  React.useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15_000);
    return () => clearInterval(timer);
  }, []);
  return (
    <section className="space-y-2.5">
      <h3 className="font-heading text-lg font-bold">{t("soon.title")}</h3>
      <ul className="space-y-2.5">
        {items.map((a) => {
          const minutes = a.at ? minutesUntil(a.at, now) : 0;
          return (
            <li key={a.id}>
              <Link
                href={a.url}
                onClick={onGo}
                className={cn(
                  CARD,
                  "block hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  a.mine && "border-2 border-primary",
                )}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-bold text-primary">
                    {minutes > 0 ? t("soon.in", { minutes }) : t("soon.now")}
                    {a.practice && (
                      <span className="ml-2 inline-block rounded-md bg-secondary px-2 font-semibold text-foreground">{t("practice")}</span>
                    )}
                  </span>
                  {a.mine && (
                    <span className="shrink-0 rounded-md bg-accent px-2 font-bold text-accent-foreground">{t("soon.yours")}</span>
                  )}
                </span>
                <strong className="block break-words text-lg leading-7">{match(a)}</strong>
                <span className="block break-words text-muted-foreground">
                  {[pickField(locale, a, "game"), pickField(locale, a, "text"), pickField(locale, a, "place")].filter(Boolean).join(", ")}
                </span>
                {a.at && <span className="block text-muted-foreground">{t("soon.about", { time: timeInWords(locale, a.at) })}</span>}
              </Link>
            </li>
          );
        })}
      </ul>
      <Link
        href={`/events/${items[0]?.event}/schedule${items[0]?.at ? `?day=${dayOf(items[0].at)}` : ""}`}
        onClick={onGo}
        className={cn(BUTTON, LINE, "w-full")}
      >
        {t("soon.all")}
      </Link>
    </section>
  );
}

const FIRST = new Set(["SCORE_NOW", "PLAY_NOW"]);

export function AlertLines({
  items,
  onGo,
  onAsked,
}: {
  items: readonly MyAlert[];
  onGo: () => void;
  onAsked: () => Promise<void>;
}) {
  const soon = items.filter((a) => a.kind === "STARTS_SOON");
  const first = soon.length ? items.filter((a) => FIRST.has(a.kind)) : [];
  const rest = items.filter((a) => a.kind !== "STARTS_SOON" && !first.includes(a));
  return (
    <div className="space-y-4">
      {first.length > 0 && <Lines items={first} onGo={onGo} onAsked={onAsked} />}
      {soon.length > 0 && <StartingSoon items={soon} onGo={onGo} />}
      {rest.length > 0 && <Lines items={rest} onGo={onGo} onAsked={onAsked} />}
    </div>
  );
}

function Lines({
  items,
  onGo,
  onAsked,
}: {
  items: readonly MyAlert[];
  onGo: () => void;
  onAsked: () => Promise<void>;
}) {
  const { t, match, where, title, about } = useAlertWords();
  return (
    <ul className="space-y-2.5">
      {items.map((a) => {
        const isMatch = Boolean(a.item_id);
        if (a.kind === "CAN_SCORE") return <CanScore key={a.id} alert={a} onAsked={onAsked} />;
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
