"use client";

import type { StageEntry, StageProgramme } from "@moc-community/api-client";
import { Check, Play, RotateCcw, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { CARD, H2, Head, MAIN, SOFT } from "@/components/domain/control/bits";
import { BUTTON, DARK, LINE, PROBLEM, useSignedIn } from "@/components/domain/news/bits";
import { SearchBox } from "@/components/domain/search-box";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { deskHref } from "@/lib/event-desk";
import { fetchStage, tapStage } from "@/lib/events/control-api";
import { stageHref, stageLists, stageProblem, type StageAction } from "@/lib/events/stage";
import { pickField } from "@/lib/pick";
import { onlyScoresMatches } from "@/lib/roles";
import { cn } from "@/lib/utils";

const AGAIN_MS = 10_000;
/** From so many names on a search field helps. */
const MANY = 8;

/** Who is on stage now (spec 062). For the scorer of the programme and for the admins. */
export function StagePage({ slug, categoryId }: { slug: string; categoryId: string }) {
  const t = useTranslations("stagePage");
  const locale = useLocale();
  const ready = useSignedIn(stageHref(slug, categoryId));
  const { session, refreshSession } = useAuth();
  const [data, setData] = React.useState<StageProgramme | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [ending, setEnding] = React.useState(false);
  const [text, setText] = React.useState("");
  /** An answer that was asked for before a tap must not bring the old list back. */
  const turn = React.useRef(0);

  const load = React.useCallback(async () => {
    const mine = turn.current;
    const res = await orOffline(fetchStage(slug, categoryId));
    if (mine !== turn.current) return;
    if (res.ok && res.data) {
      setData(res.data);
      setProblem((old) => (old === "offline" ? null : old));
    } else {
      setProblem(stageProblem(res.status, res.errorBody?.code));
    }
  }, [slug, categoryId]);

  React.useEffect(() => {
    if (!ready) return;
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    const timer = setInterval(again, AGAIN_MS);
    document.addEventListener("visibilitychange", again);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
    };
  }, [ready, load]);

  const tap = async (action: StageAction, entry?: StageEntry) => {
    turn.current += 1;
    setBusy(true);
    const res = await orOffline(tapStage(slug, categoryId, action, entry?.id));
    turn.current += 1;
    setBusy(false);
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
      setEnding(false);
      setText("");
      // The job of the scorer ends with the programme, and comes back when it is opened again.
      if (action === "OVER" || action === "REOPEN") void refreshSession();
      return;
    }
    const why = stageProblem(res.status, res.errorBody?.code);
    if (res.status !== 0) await load();
    setProblem(why);
  };

  const name = (e: StageEntry) => pickField(locale, e, "name");
  const about = (e: StageEntry) => [pickField(locale, e, "village_unit"), e.title].filter(Boolean).join(" · ");
  const problemBox = problem && (
    <div role="alert" className={cn(PROBLEM, "space-y-2")}>
      <p>{t(`problem.${problem}`)}</p>
      {!data && (problem === "offline" || problem === "failed") && (
        <button type="button" onClick={() => void load()} className={cn(BUTTON, LINE, "w-full")}>
          {t("tryAgain")}
        </button>
      )}
    </div>
  );
  const back = `/work/events/${slug}/control`;
  if (!data) {
    return (
      <div className="mx-auto max-w-3xl space-y-4 pb-10">
        <Head title={t("title")} back={back} />
        {problemBox || <LoadingBox className="h-72 rounded-xl bg-secondary" />}
      </div>
    );
  }

  const over = data.over_at !== null;
  const may = data.refused === "";
  const { live, waiting, done } = stageLists(data.entries, text);
  const left = data.entries.filter((e) => e.state === "WAITING").length;
  const button = (words: string, onClick: () => void, look: string, icon?: React.ReactNode, label = words) => (
    <button type="button" disabled={busy} aria-label={label} onClick={onClick} className={cn(BUTTON, look)}>
      {icon}
      {words}
    </button>
  );
  const row = (e: StageEntry, words: string, action: StageAction, look: string) => (
    <li key={e.id} className="flex items-center gap-3 py-2.5">
      <div className="min-w-0 flex-1">
        <strong className="block break-words text-[17px] leading-6">{name(e)}</strong>
        {about(e) && <span className="block break-words text-muted-foreground">{about(e)}</span>}
      </div>
      {may && !over && button(words, () => void tap(action, e), cn(look, "shrink-0"), undefined, `${words}: ${name(e)}`)}
    </li>
  );

  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-10">
      <Head title={[pickField(locale, data, "game"), pickField(locale, data, "name")].filter(Boolean).join(" · ")} sub={t("title")} back={back} />
      {problemBox}
      {!may && !problem && !over && <p className={SOFT}>{t(`problem.${stageProblem(403, data.refused)}`)}</p>}

      {over ? (
        <section className={cn(SOFT, "space-y-3")}>
          <p className="flex items-center gap-2.5 font-heading text-xl font-bold">
            <Check className="h-6 w-6 shrink-0" strokeWidth={3} aria-hidden="true" />
            {t("over")}
          </p>
          {may && (
            <>
              <p>{t("overHint")}</p>
              {button(t("reopen"), () => void tap("REOPEN"), cn(LINE, "w-full"), <RotateCcw className="h-5 w-5 shrink-0" aria-hidden="true" />)}
            </>
          )}
        </section>
      ) : (
        <section aria-live="polite" className={cn(CARD, live && "border-2 border-primary")}>
          <h2 className={live ? "font-bold text-primary" : "text-muted-foreground"}>{t(live ? "onStage" : data.started_at ? "nobody" : "notStarted")}</h2>
          {live && (
            <>
              <p>
                <strong className="block break-words font-heading text-2xl leading-8">{name(live)}</strong>
                {about(live) && <span className="block break-words text-muted-foreground">{about(live)}</span>}
              </p>
              {may &&
                button(
                  t("done"),
                  () => void tap("DONE", live),
                  cn(DARK, "min-h-15 w-full text-lg"),
                  <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />,
                  `${t("done")}: ${name(live)}`,
                )}
            </>
          )}
          {!data.started_at &&
            may &&
            button(t("start"), () => void tap("START"), cn(MAIN, "min-h-15 w-full text-lg"), <Play className="h-5 w-5 shrink-0" aria-hidden="true" />)}
        </section>
      )}

      {data.entries.length === 0 && <p className={SOFT}>{t("empty")}</p>}
      {data.entries.length > MANY && <SearchBox label={t("find")} value={text} onChange={setText} />}

      {data.entries.length > 0 && (
        <section>
          <h2 className={H2}>{t("waiting", { count: left })}</h2>
          {may && !over && left > 0 && <p className="text-muted-foreground">{t(live || done.length ? "anyOrder" : "namesOptional")}</p>}
          {waiting.length > 0 ? (
            <ul className="divide-y divide-border">{waiting.map((e) => row(e, t("putOnStage"), "LIVE", MAIN))}</ul>
          ) : (
            <p className="py-2 text-muted-foreground">{t(left ? "notFound" : "allDone")}</p>
          )}
        </section>
      )}
      {done.length > 0 && (
        <section>
          <h2 className={H2}>{t("doneList", { count: done.length })}</h2>
          <ul className="divide-y divide-border">{done.map((e) => row(e, t("putBack"), "BACK", LINE))}</ul>
        </section>
      )}

      {may && !over && data.started_at && (
        <section className="space-y-3 border-t border-border pt-4">
          {ending ? (
            <div role="alertdialog" aria-label={t("end")} className={cn(SOFT, "space-y-3")}>
              <p className="font-semibold">{left && done.length ? t("endAskLeft", { count: left }) : t("endAsk")}</p>
              <div className="grid grid-cols-2 gap-2">
                {button(t("endYes"), () => void tap("OVER"), DARK)}
                {button(t("endNo"), () => setEnding(false), LINE)}
              </div>
            </div>
          ) : (
            button(t("end"), () => setEnding(true), cn(LINE, "w-full"))
          )}
        </section>
      )}
      {over && !onlyScoresMatches(session.profile?.roles) && (
        <Link href={deskHref(slug, "winners")} className={cn(BUTTON, LINE, "w-full")}>
          <Trophy className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("places")}
        </Link>
      )}
      {over && (
        <Link href={`/events/${slug}/schedule`} className={cn(BUTTON, LINE, "w-full")}>
          {t("toSchedule")}
        </Link>
      )}
    </div>
  );
}
