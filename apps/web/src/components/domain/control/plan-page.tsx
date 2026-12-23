"use client";

import type { DayPlan, PlanSettings } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, H2, Head, MAIN, Said, SOFT } from "@/components/domain/control/bits";
import { ClashList, PlanResult } from "@/components/domain/control/plan-result";
import { HoursCard, PlanGameCard } from "@/components/domain/control/plan-settings";
import { useView } from "@/components/domain/control/use-view";
import { BUTTON, LINE, PROBLEM, useSignedIn } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { changeGame, hoursOk, splitGames } from "@/lib/day-plan";
import { fetchPlan, savePlan, tryPlan } from "@/lib/events/plan-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type Answer = Awaited<ReturnType<typeof fetchPlan>>;

/** Spec 041: enter courts, minutes and hours, look at the plan, and only then make it the schedule. */
export function PlanPage({ slug }: { slug: string }) {
  const t = useTranslations("dayPlan");
  const locale = useLocale();
  const ready = useSignedIn(`/work/events/${slug}/plan`);
  const view = useView();
  const [plan, setPlan] = React.useState<DayPlan | null>(null);
  const [settings, setSettings] = React.useState<PlanSettings | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [saved, setSaved] = React.useState(false);
  const alertRef = React.useRef<HTMLParagraphElement>(null);

  const take = React.useCallback(
    (res: Answer): boolean => {
      if (res.ok && res.data) {
        setPlan(res.data);
        setSettings(res.data.settings);
        setProblem(null);
        return true;
      }
      const code = String(res.errorBody?.code ?? "");
      setProblem(res.status === 0 ? "offline" : res.status === 401 || res.status === 403 ? "denied" : t.has(`problem.${code}`) ? code : "failed");
      return false;
    },
    [t],
  );
  const load = React.useCallback(async () => void take(await orOffline(fetchPlan(slug))), [slug, take]);
  React.useEffect(() => {
    if (ready) void load();
  }, [ready, load]);
  React.useEffect(() => {
    if (problem) alertRef.current?.scrollIntoView({ block: "center" });
  }, [problem]);

  const alert = problem && (
    <p ref={alertRef} role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}{" "}
      {(!settings || problem === "games_changed") && problem !== "denied" && problem !== "event_needs_date" && (
        <button type="button" onClick={() => void load()} className="min-h-12 font-bold underline">
          {t("tryAgain")}
        </button>
      )}
    </p>
  );
  const wrap = (children: React.ReactNode) => <div className="mx-auto max-w-3xl space-y-4 pb-10">{children}</div>;
  const home = `/work/events/${slug}?tab=schedule`;

  if (!plan || !settings) {
    return wrap(
      <>
        <Head title={t("title")} back={home} />
        {alert}
        {!problem && <LoadingBox className="h-72 rounded-xl bg-secondary" />}
      </>,
    );
  }

  const send = async (request: Promise<Answer>) => {
    setBusy(true);
    setProblem(null);
    const ok = take(await orOffline(request));
    setBusy(false);
    return ok;
  };
  const make = async () => {
    setSaved(false);
    if (!hoursOk(settings)) setProblem("hours");
    else if (await send(tryPlan(slug, settings))) view.open("plan");
  };
  const accept = async () => {
    if (plan.saved && !window.confirm(t("confirmReplace"))) return;
    if (await send(savePlan(slug, settings))) {
      setSaved(true);
      view.close();
    }
  };

  if (view.name === "plan") {
    return wrap(
      <>
        <Head title={t("planTitle")} onBack={view.close} />
        {alert}
        <PlanResult plan={plan} />
        {plan.can_save ? (
          <div className="space-y-2">
            <button type="button" disabled={busy} onClick={() => void accept()} className={cn(BUTTON, MAIN, "w-full")}>
              {t("use")}
            </button>
            <p className="text-muted-foreground">{t("useHint")}</p>
          </div>
        ) : (
          <p className={SOFT}>{t(plan.begun ? "problem.already_begun" : "noDrawYet")}</p>
        )}
        <button type="button" onClick={view.close} className={cn(BUTTON, LINE, "w-full")}>
          {t("change")}
        </button>
      </>,
    );
  }

  const { played, empty } = splitGames(plan.games);
  const nameOf = (id: string) => pickField(locale, plan.games.find((g) => g.id === id), "name");
  return wrap(
    <>
      <Head title={t("title")} back={home} />
      {alert}
      {saved && (
        <Said text={t("saved")}>
          <Link href={`/events/${slug}/schedule`} className={cn(BUTTON, LINE, "w-full text-foreground")}>
            {t("openSchedule")}
          </Link>
        </Said>
      )}
      {plan.saved && (
        <section className={CARD}>
          <h2 className={H2}>{t("nowTitle")}</h2>
          <ClashList rows={plan.saved_clashes} none={t("nowGood")} title={t("nowBad", { count: plan.saved_clashes.length })} />
        </section>
      )}
      {plan.begun && <p className={SOFT}>{t("problem.already_begun")}</p>}
      {!plan.begun && (
        <>
          <p className="text-muted-foreground">{t("intro")}</p>
          <HoursCard settings={settings} firstDay={plan.first_day} onChange={setSettings} />
          {played.length === 0 && <p className={SOFT}>{t("noEntries")}</p>}
          <ul className="space-y-3">
            {played.map((game) => {
              const mine = settings.games.find((g) => g.id === game.id);
              return (
                mine && (
                  <PlanGameCard
                    key={game.id}
                    game={game}
                    mine={mine}
                    settings={settings}
                    firstDay={plan.first_day}
                    nameOf={nameOf}
                    onChange={(change) => setSettings(changeGame(settings, game.id, change))}
                  />
                )
              );
            })}
          </ul>
          {empty.length > 0 && (
            <p className="text-muted-foreground">
              {t("withoutEntries", { games: empty.map((g) => nameOf(g.id)).join(", ") })}
            </p>
          )}
          {played.length > 0 && (
            <button type="button" disabled={busy} onClick={() => void make()} className={cn(BUTTON, MAIN, "w-full")}>
              {t(busy ? "making" : "make")}
            </button>
          )}
        </>
      )}
    </>,
  );
}
