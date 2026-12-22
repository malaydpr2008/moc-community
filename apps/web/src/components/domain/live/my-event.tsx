"use client";

import * as React from "react";
import { Bell, BellOff, BellRing, Share, Star } from "lucide-react";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { fetchPushKey } from "@/lib/events/api";
import { LiveItemCard } from "./live-item-card";
import {
  alertsWanted,
  currentAlertSupport,
  refreshAlerts,
  turnAlertsOff,
  turnAlertsOn,
  type Follows,
  type TurnOnResult,
} from "./use-follows";

type AlertState = "loading" | "off" | "on" | "install" | "unsupported" | "denied" | "unavailable" | "failed";

/**
 * "Notify me" for one event, with Home Screen steps on iPhone and iPad.
 * `purpose` says what the alerts are for on a page that is not about following players.
 */
export function AlertsCard({ slug, follows, purpose }: { slug: string; follows?: Follows; purpose?: string }) {
  const t = useTranslations("live.alerts");
  const [state, setState] = React.useState<AlertState>("loading");
  const [busy, setBusy] = React.useState(false);
  const [steps, setSteps] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    void fetchPushKey().then((key) => {
      if (!active) return;
      // No server keys: alerts are off for the whole site, so the card stays hidden.
      if (!key.ok || !key.data?.enabled) return setState("unsupported");
      const support = currentAlertSupport();
      if (support !== "ok") return setState(support);
      if (Notification.permission === "denied") return setState("denied");
      const isOn = alertsWanted(slug) && Notification.permission === "granted";
      setState(isOn ? "on" : "off");
      if (isOn && purpose) void refreshAlerts(slug);
    }, () => {}); // Without internet the card stays hidden.
    return () => {
      active = false;
    };
  }, [slug, purpose]);

  if (state === "loading" || state === "unsupported") return null;

  const watching = follows ? follows.followed.length + follows.own.length : 0;

  async function on() {
    setBusy(true);
    const result: TurnOnResult = await turnAlertsOn(slug);
    setBusy(false);
    setState(result === "on" ? "on" : result);
  }

  async function off() {
    setBusy(true);
    await turnAlertsOff(slug);
    setBusy(false);
    setState("off");
  }

  return (
    <section className="rounded-xl border border-border bg-card p-4 shadow-xs">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-orange-100 text-orange-700 dark:bg-orange-950/60 dark:text-orange-300">
          {state === "on" ? <BellRing className="h-5 w-5" /> : <Bell className="h-5 w-5" />}
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-bold">{state === "on" ? t("onTitle") : t("title")}</p>
          <p className="text-sm text-muted-foreground">
            {purpose ? purpose : state === "on" ? (watching ? t("onWatching", { count: watching }) : t("onNoticesOnly")) : t("what")}
          </p>
        </div>
        {state === "on" ? (
          <Button variant="outline" disabled={busy} onClick={() => void off()}>
            <BellOff className="h-4 w-4" />
            {t("turnOff")}
          </Button>
        ) : state === "install" ? (
          <Button variant="outline" onClick={() => setSteps((v) => !v)} aria-expanded={steps}>
            {t("notifyMe")}
          </Button>
        ) : state === "denied" ? null : (
          <Button disabled={busy} onClick={() => void on()}>
            <Bell className="h-4 w-4" />
            {t("notifyMe")}
          </Button>
        )}
      </div>
      {state === "denied" && <p className="mt-3 text-sm text-amber-700 dark:text-amber-400">{t("denied")}</p>}
      {(state === "unavailable" || state === "failed") && (
        <p className="mt-3 text-sm text-amber-700 dark:text-amber-400">{t("failed")}</p>
      )}
      {state === "install" && steps && (
        <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm">
          <li>{t("iphone1")}</li>
          <li>
            {t("iphone2")} <Share aria-hidden="true" className="inline h-4 w-4 align-text-bottom" />
          </li>
          <li>{t("iphone3")}</li>
          <li>{t("iphone4")}</li>
        </ol>
      )}
      {!purpose && state !== "on" && !watching && <p className="mt-3 text-xs text-muted-foreground">{t("starHint")}</p>}
    </section>
  );
}

/** The followed players' and the member's own matches, on top of the hub. */
export function MyEvent({ slug, follows }: { slug: string; follows: Follows }) {
  const t = useTranslations("live.follow");
  if (!follows.items.length) return null;
  return (
    <section aria-labelledby="hub-mine" className="space-y-3">
      <h2 id="hub-mine" className="flex items-center gap-2 text-lg font-bold">
        <Star className="h-5 w-5 fill-amber-400 text-amber-500" />
        {t("myEvent")}
      </h2>
      <div className="grid gap-3 sm:grid-cols-2">
        {follows.items.map((item) => (
          <LiveItemCard key={`mine-${item.id}`} item={item} slug={slug} follows={follows} />
        ))}
      </div>
    </section>
  );
}
