"use client";

import { Bell, BellRing, X } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { alertsWanted, currentAlertSupport, turnAlertsOn, useFollows } from "@/components/domain/live/use-follows";
import { BUTTON, LINE } from "@/components/domain/news/bits";
import { matchAlertNote, type MatchAlertNote } from "@/lib/match-alerts";
import { cn } from "@/lib/utils";

const NOTE_MS = 9_000;

/** "Tell me when this match goes live" for the matches of one event (spec 056, story 5). */
export function useMatchAlerts(slug: string) {
  const follows = useFollows(slug);
  const { matches, signedIn, toggleMatch } = follows;
  const [note, setNote] = React.useState<MatchAlertNote | null>(null);
  const [busy, setBusy] = React.useState("");

  React.useEffect(() => {
    if (!note) return;
    const timer = setTimeout(() => setNote(null), NOTE_MS);
    return () => clearTimeout(timer);
  }, [note]);

  const tap = async (id: string) => {
    if (busy) return;
    setBusy(id);
    setNote(null);
    const on = !matches.includes(id);
    // The browser only asks for permission straight after a tap, so this comes first.
    const support = currentAlertSupport();
    const ready = support === "ok" && alertsWanted(slug) && Notification.permission === "granted";
    const phone = !on || ready ? "on" : support === "ok" ? await turnAlertsOn(slug).catch(() => "failed" as const) : support;
    const next = matchAlertNote(on, phone, signedIn);
    const saved = next.keeps ? await toggleMatch(id) : true;
    setNote(saved ? next.note : "failed");
    setBusy("");
  };

  return { isOn: (id: string) => matches.includes(id), tap, busy, note, clear: () => setNote(null) };
}

type MatchAlerts = ReturnType<typeof useMatchAlerts>;

/** The small bell of a row. */
export function MatchBell({ alerts, id, name }: { alerts: MatchAlerts; id: string; name: string }) {
  const t = useTranslations("matchAlert");
  const on = alerts.isOn(id);
  const Icon = on ? BellRing : Bell;
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={t("label", { name })}
      disabled={alerts.busy === id}
      onClick={() => void alerts.tap(id)}
      className={cn(
        "inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        on ? "border-primary bg-primary text-primary-foreground" : "border-input bg-background hover:border-primary",
      )}
    >
      <Icon className="h-5 w-5" aria-hidden="true" />
    </button>
  );
}

/** What happened after the tap, above the bottom bar of the phone. */
export function MatchAlertSaid({ alerts }: { alerts: MatchAlerts }) {
  const t = useTranslations("matchAlert");
  return (
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-20 z-40 px-4 lg:bottom-6">
      {alerts.note && (
        <div className="pointer-events-auto mx-auto flex max-w-md items-start gap-2 rounded-xl bg-foreground p-3.5 text-background shadow-lg">
          <p className="min-w-0 flex-1 py-1.5">{t(`said.${alerts.note}`)}</p>
          <button
            type="button"
            onClick={alerts.clear}
            aria-label={t("close")}
            className="-m-1.5 inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-background"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );
}

/** The same with words, on the page of the match. */
export function MatchAlertButton({ slug, matchId }: { slug: string; matchId: string }) {
  const t = useTranslations("matchAlert");
  const alerts = useMatchAlerts(slug);
  const on = alerts.isOn(matchId);
  const Icon = on ? BellRing : Bell;
  return (
    <>
      <button
        type="button"
        aria-pressed={on}
        disabled={alerts.busy === matchId}
        onClick={() => void alerts.tap(matchId)}
        className={cn(BUTTON, on ? "border border-primary bg-primary text-primary-foreground" : LINE, "w-full sm:w-auto")}
      >
        <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t(on ? "on" : "tellMe")}
      </button>
      <MatchAlertSaid alerts={alerts} />
    </>
  );
}
