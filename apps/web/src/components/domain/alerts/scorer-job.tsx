"use client";

import type { MatchForPerson, PersonAccess, PersonScoring, WhichMatch } from "@moc-community/api-client";
import { ArrowLeft, ChevronRight } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { SearchBox } from "@/components/domain/search-box";
import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { fetchPersonScoring } from "@/lib/events/alerts-api";
import { giveMatch, takeMatchBack } from "@/lib/events/control-api";
import { timeInWords } from "@/lib/events/event-home";
import { matchesFor, scorerProblem } from "@/lib/events/scorer-job";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

interface Props {
  slug: string;
  person: PersonAccess;
  /** The list of matches takes the place of the person's other jobs. */
  choosing: boolean;
  onChoosing: (on: boolean) => void;
  /** The person as the server has them now. */
  onPerson: (person: PersonAccess) => void;
}

/** Make this person the scorer of one match, or take it back (spec 067). The right belongs to the
 * match and ends with it, so there is no switch that stays on. */
export function ScorerJob({ slug, person, choosing, onChoosing, onPerson }: Props) {
  const t = useTranslations("alerts.access.scorer");
  const locale = useLocale();
  const [data, setData] = React.useState<PersonScoring | null>(null);
  const [text, setText] = React.useState("");
  const [said, setSaid] = React.useState<string | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const name = pickField(locale, person, "name");
  const told = React.useRef(onPerson);
  React.useEffect(() => {
    told.current = onPerson;
  });

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchPersonScoring(slug, person.id));
    if (res.ok && res.data) {
      setData(res.data);
      told.current(res.data.person);
    } else setProblem((old) => old ?? scorerProblem(res.status, res.errorBody?.code));
  }, [slug, person.id]);

  React.useEffect(() => {
    if (choosing) void load();
  }, [choosing, load]);

  // The button stands far down the page, and the list is short or long.
  const top = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (choosing) top.current?.scrollIntoView({ block: "center" });
  }, [choosing]);
  const close = () => {
    onChoosing(false);
    requestAnimationFrame(() => document.getElementById(`scorer-${person.id}`)?.scrollIntoView({ block: "center" }));
  };

  const sides = (m: { side_a: string; side_b: string }) =>
    m.side_a || m.side_b ? t("versus", { a: sideName(m.side_a, locale), b: sideName(m.side_b, locale) }) : "";
  /** Which match it is: nobody should have to guess. */
  const words = (m: WhichMatch | MatchForPerson) => {
    const game = [pickField(locale, m, "game"), pickField(locale, m, "group")].filter(Boolean).join(" · ");
    const live = "live" in m && m.live;
    // The place of a stage programme is often its group once more.
    const at = "place" in m ? pickField(locale, m, "place") : "";
    const place = at === pickField(locale, m, "group") ? "" : at;
    return {
      title: sides(m) || game,
      about: [sides(m) ? game : "", place, live ? t("live") : m.planned_at ? timeInWords(locale, m.planned_at) : t("noTime")]
        .filter(Boolean)
        .join(" · "),
    };
  };

  const give = async (m: MatchForPerson, sure = false): Promise<void> => {
    if (!sure && m.plays_then) {
      if (!window.confirm(t("surePlays", { name }))) return;
      sure = true;
    }
    setBusy(true);
    setProblem(null);
    const res = await orOffline(
      giveMatch(slug, m.id, { member_id: person.id, instead_of: null, sure, asked_for: m.asked, appoint: true }),
    );
    if (!res.ok) {
      setBusy(false);
      // The plan changed since the list was loaded.
      if (res.errorBody?.code === "plays_then" && !sure) return give({ ...m, plays_then: true });
      setProblem(scorerProblem(res.status, res.errorBody?.code));
      if (res.status !== 0) void load();
      return;
    }
    await load();
    setBusy(false);
    // "Scores now" with this match says that it worked.
    close();
  };

  const takeBack = async (m: WhichMatch) => {
    if (!window.confirm(t("sureBack", { name }))) return;
    setBusy(true);
    setSaid(null);
    setProblem(null);
    const res = await orOffline(takeMatchBack(slug, m.id, person.id));
    if (res.ok) setSaid(t("tookBack"));
    else setProblem(scorerProblem(res.status, res.errorBody?.code));
    if (res.status !== 0) await load();
    setBusy(false);
  };

  const trouble = problem && (
    <p role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}
    </p>
  );

  if (choosing) {
    const { shown, more } = matchesFor(data?.free ?? [], text);
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={() => {
            setProblem(null);
            close();
          }}
          className="-ml-1 inline-flex min-h-12 max-w-full items-center gap-2 text-left font-semibold hover:text-primary"
        >
          <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span className="min-w-0 break-words">{name}</span>
        </button>
        <div ref={top}>
          <h3 className="break-words font-heading text-[22px] font-bold leading-7">{t("chooseFor", { name })}</h3>
        </div>
        {trouble}
        {!data && !problem && <LoadingBox className="h-40 rounded-xl bg-secondary" />}
        {data && data.free.length === 0 && <p className="rounded-xl bg-secondary p-4">{t("none")}</p>}
        {data && data.free.length > 0 && (
          <>
            <SearchBox label={t("search")} value={text} onChange={setText} />
            <ul className="space-y-2">
              {shown.map((m) => {
                const { title, about } = words(m);
                return (
                  <li key={m.id}>
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={`${t("give")}: ${title}, ${about}`}
                      onClick={() => void give(m)}
                      className="flex min-h-16 w-full items-center gap-2 rounded-xl border border-border bg-background p-3.5 text-left hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
                    >
                      <span className="min-w-0 flex-1">
                        <strong className="block break-words text-[17px] leading-6">{title}</strong>
                        <span className="block break-words text-muted-foreground">{about}</span>
                        {m.asked && <span className="block font-semibold text-emerald-800 dark:text-emerald-200">{t("asked")}</span>}
                        {m.plays_then && <span className="block font-semibold text-amber-900 dark:text-amber-200">{t("playsThen")}</span>}
                      </span>
                      <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                    </button>
                  </li>
                );
              })}
            </ul>
            {shown.length === 0 && <p className="rounded-xl bg-secondary p-4">{t("nothing")}</p>}
            {more > 0 && <p className="text-muted-foreground">{t("more", { count: more })}</p>}
          </>
        )}
      </div>
    );
  }

  const now = person.scores ? words(person.scores) : null;
  return (
    <div id={`scorer-${person.id}`} className="space-y-3 py-2.5">
      <p>
        <span className="block text-[17px] font-semibold leading-6">{t("name")}</span>
        <span className="block break-words text-muted-foreground">{t("about")}</span>
      </p>
      {trouble}
      {said && (
        <p role="status" className="font-semibold text-emerald-800 dark:text-emerald-200">
          {said}
        </p>
      )}
      {now && person.scores ? (
        <div className="space-y-3 rounded-xl border-2 border-emerald-700 p-3.5">
          <p>
            <span className="block text-muted-foreground">{t("now")}</span>
            <strong className="block break-words text-[17px] leading-6">{now.title}</strong>
            <span className="block break-words">{now.about}</span>
          </p>
          <button type="button" disabled={busy} onClick={() => person.scores && void takeBack(person.scores)} className={cn(BUTTON, LINE, "w-full")}>
            {t("takeBack")}
          </button>
        </div>
      ) : (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            setSaid(null);
            setProblem(null);
            onChoosing(true);
          }}
          className={cn(BUTTON, LINE, "w-full")}
        >
          {t("choose")}
        </button>
      )}
    </div>
  );
}
