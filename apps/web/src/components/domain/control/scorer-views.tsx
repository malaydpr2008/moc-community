"use client";

import type { ControlItem, ControlPlace, MatchScorers, PersonAccess, Scorer, WhichMatch } from "@moc-community/api-client";
import { QrCode } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MatchCode } from "@/components/domain/control/match-code";
import { CARD, H2, Head, MAIN, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { SearchBox } from "@/components/domain/search-box";
import { ShareButton } from "@/components/domain/ShareButton";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { fetchAccess } from "@/lib/events/alerts-api";
import { fetchMatchScorers, giveMatch, takeMatchBack } from "@/lib/events/control-api";
import { timeInWords } from "@/lib/events/event-home";
import { giveAnswer, type GiveAnswer } from "@/lib/events/scoring";
import { choicesFrom, type Choice } from "@/lib/events/scorer-search";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** Another admin may give a match at the same time, so an open page asks again. */
const AGAIN_MS = 10_000;
/** Somebody stands here with the phone in the hand. */
const CODE_AGAIN_MS = 3_000;

type Tried = { person: Choice | null; instead: string | null };

/** Anybody who has signed in once, by name or village, while the admin types. */
function useFound(slug: string, text: string) {
  const [found, setFound] = React.useState<PersonAccess[] | null>(null);
  const [problem, setProblem] = React.useState<"offline" | "denied" | "failed" | null>(null);
  const wanted = text.trim();
  React.useEffect(() => {
    setFound(null);
    setProblem(null);
    if (wanted.length < 2) return;
    let active = true;
    const timer = setTimeout(async () => {
      const res = await orOffline(fetchAccess(slug, wanted));
      if (!active) return;
      if (res.ok && res.data) setFound(res.data.people);
      else setProblem(res.status === 0 ? "offline" : res.status === 401 || res.status === 403 ? "denied" : "failed");
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [slug, wanted]);
  return { found, problem, searching: wanted.length >= 2 };
}

/** Who scores this match? Give it, move it, take it back, or score it yourself (spec 055, stories 1, 5 and 6). */
export function ScorerView({
  slug,
  item,
  place,
  me,
  code = false,
  onCode,
  onBack,
  onOther,
  onSaid,
  children,
}: {
  slug: string;
  item: ControlItem;
  place: ControlPlace;
  me: string;
  /** The QR code of this match, and under it whoever scanned it. */
  code?: boolean;
  onCode: () => void;
  onBack: () => void;
  onOther: (id: string) => void;
  onSaid: (text: string) => void;
  /** What was done last here, and the way back to the schedule. */
  children?: React.ReactNode;
}) {
  const t = useTranslations("control.scorer");
  const tc = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const [data, setData] = React.useState<MatchScorers | null>(null);
  const [answer, setAnswer] = React.useState<(GiveAnswer & { tried: Tried }) | null>(null);
  const [busy, setBusy] = React.useState(false);
  const box = React.useRef<HTMLDivElement>(null);
  const [text, setText] = React.useState("");
  const { found, problem, searching } = useFound(slug, text);
  const id = item.id;
  /** Which match it is, in one line: the admin must never have to guess (ADR 0021). */
  const which = (m: WhichMatch | null | undefined) =>
    m
      ? [
          m.side_a || m.side_b ? tc("versus", { a: sideName(m.side_a, locale), b: sideName(m.side_b, locale) }) : "",
          pickField(locale, m, "game"),
          pickField(locale, m, "group"),
          m.planned_at ? names.time(m.planned_at) : "",
        ]
          .filter(Boolean)
          .join(" · ")
      : t("anotherMatch");
  const nameOf = (p: Scorer) => pickField(locale, p, "name");

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchMatchScorers(slug, id));
    if (res.ok && res.data) {
      setData(res.data);
      setAnswer((old) => (old?.kind === "problem" ? null : old));
      return;
    }
    setAnswer((old) => old ?? { ...giveAnswer(res.status, res.errorBody), tried: { person: null, instead: null } });
  }, [slug, id]);

  React.useEffect(() => {
    void load();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, code ? CODE_AGAIN_MS : AGAIN_MS);
    return () => clearInterval(timer);
  }, [load, code]);

  React.useEffect(() => {
    if (answer) box.current?.scrollIntoView({ block: "center" });
  }, [answer]);

  const give = async (person: Choice | null, instead: string | null, sure = false) => {
    setBusy(true);
    const res = await orOffline(
      giveMatch(slug, id, {
        member_id: person?.id ?? null,
        instead_of: instead,
        sure,
        asked_for: person?.asked ?? false,
        appoint: person?.byName ?? false,
      }),
    );
    setBusy(false);
    if (!res.ok || !res.data) {
      setAnswer({ ...giveAnswer(res.status, res.errorBody), tried: { person, instead } });
      void load();
      return;
    }
    setAnswer(null);
    setText("");
    void load();
    onSaid(person ? t("given", { name: nameOf(person) }) : t("givenMe"));
  };

  const takeBack = async (holder: Scorer) => {
    setBusy(true);
    const res = await orOffline(takeMatchBack(slug, id, holder.id));
    setBusy(false);
    if (res.ok) {
      void load();
      return onSaid(t("tookBack", { name: nameOf(holder) }));
    }
    setAnswer({ ...giveAnswer(res.status, res.errorBody), tried: { person: null, instead: null } });
    void load();
  };

  const holder = data?.holder ?? null;
  const mine = holder?.id === me;
  const givenBy = (by: Scorer | null | undefined, at: string | null | undefined) =>
    by && at ? t(by.id === me ? "byMe" : "by", { name: nameOf(by), time: timeInWords(locale, at) }) : "";
  const button = (text: string, onClick: () => void, look: string, label = text) => (
    <button type="button" disabled={busy} aria-label={label} onClick={onClick} className={cn(BUTTON, look, "py-2")}>
      <span className="min-w-0 break-words">{text}</span>
    </button>
  );
  const offered = data?.people ?? [];
  const people: Choice[] = searching ? choicesFrom(found ?? [], offered, holder?.id) : offered.filter((p) => !code || p.asked);
  const triedName = answer?.tried.person ? nameOf(answer.tried.person) : "";

  // Whoever scanned the code stands above it: the admin must not have to scroll to them.
  return (
    <div className="flex flex-col gap-4">
      <Head title={t(code ? "codeTitle" : "who")} sub={names.place(place)} onBack={onBack} />
      {children}
      <p>
        <strong className="block break-words font-heading text-[22px] leading-7">{names.item(item, place)}</strong>
        <span className="text-muted-foreground">
          {[names.group(item), item.planned_at ? names.time(item.planned_at) : ""].filter(Boolean).join(" · ")}
        </span>
      </p>

      <div ref={box} role="alert">
        {answer?.kind === "taken" && (
          <div className="space-y-3 rounded-[14px] border-2 border-foreground bg-card p-3.5">
            <p>
              <strong className="block break-words text-lg leading-6">
                {answer.holder.id === me ? t("youHave") : t("has", { name: nameOf(answer.holder) })}
              </strong>
              <span className="text-muted-foreground">{givenBy(answer.givenBy, answer.givenAt)}</span>
            </p>
            <div className="grid gap-2">
              {button(
                answer.holder.id === me ? t("keepMe") : t("keep", { name: nameOf(answer.holder) }),
                onBack,
                DARK,
              )}
              {button(
                answer.tried.person ? t("insteadName", { name: triedName }) : t("insteadMe"),
                () => void give(answer.tried.person, answer.holder.id),
                LINE,
              )}
              {answer.nextItem && button(t("otherMatch"), () => onOther(String(answer.nextItem)), LINE)}
            </div>
          </div>
        )}
        {answer?.kind === "sure" && (
          <div className="space-y-3 rounded-[14px] border-2 border-foreground bg-card p-3.5">
            <strong className="block break-words text-lg leading-6">
              {answer.tried.person ? t(answer.why, { name: triedName }) : t(`${answer.why}_me`)}
            </strong>
            <div className="grid gap-2">
              {button(t("somebodyElse"), () => setAnswer(null), DARK)}
              {button(t("allTheSame"), () => void give(answer.tried.person, answer.tried.instead, true), LINE)}
            </div>
          </div>
        )}
        {answer?.kind === "busy" && (
          <div className="space-y-3 rounded-[14px] border-2 border-foreground bg-card p-3.5">
            <p>
              <strong className="block break-words text-lg leading-6">{t("scoresNow", { name: triedName })}</strong>
              <span className="block break-words">{which(answer.other)}</span>
              <span className="mt-1 block text-muted-foreground">{t("oneAtATime")}</span>
            </p>
            <div className="grid gap-2">
              {button(t("somebodyElse"), () => setAnswer(null), DARK)}
              {answer.otherId && button(t("showThat"), () => onOther(answer.otherId), LINE)}
            </div>
          </div>
        )}
        {answer?.kind === "left" && <p className={SOFT}>{t("requestLeft", { name: triedName })}</p>}
        {answer?.kind === "gone" && <p className={SOFT}>{tc("alreadyDone")}</p>}
        {answer?.kind === "problem" && <p className={PROBLEM}>{t(`problem.${answer.code}`)}</p>}
      </div>

      {!data && !answer && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {data && answer?.kind !== "gone" && answer?.kind !== "taken" && (
        <>
          {code && (
            <section className={cn("space-y-3", people.length > 0 && "order-1")}>
              <MatchCode itemId={id} label={t("codeOf", { what: names.item(item, place) })} className="mx-auto w-full max-w-80 rounded-xl border border-border" />
              <p className="text-center text-[17px]">{t("codeHow")}</p>
              <ShareButton
                title={t("codeShare")}
                text={names.item(item, place)}
                path={`/score/${id}`}
                className="flex justify-center"
              />
            </section>
          )}
          {!code && <section className={CARD}>
            <p>
              <strong className="block break-words text-lg leading-6">
                {holder ? (mine ? t("youHave") : t("has", { name: nameOf(holder) })) : t("nobody")}
              </strong>
              {holder && !(mine && data.given_by?.id === me) && (
                <span className="text-muted-foreground">{givenBy(data.given_by, data.given_at)}</span>
              )}
            </p>
            {!mine && button(t("myself"), () => void give(null, holder?.id ?? null), cn(holder || !data.people.length ? MAIN : LINE, "w-full"))}
            {holder && button(t("takeBack"), () => void takeBack(holder), cn(LINE, "w-full"))}
          </section>}

          {!code && (
            <button type="button" onClick={onCode} className={cn(BUTTON, LINE, "min-h-15 w-full gap-3 py-2 text-left")}>
              <QrCode className="h-7 w-7 shrink-0" aria-hidden="true" />
              <span className="min-w-0 flex-1">
                <span className="block">{t("showCode")}</span>
                <span className="block text-base font-normal text-muted-foreground">{t("showCodeHint")}</span>
              </span>
            </button>
          )}

          <section className="space-y-3" aria-live={code ? "polite" : undefined}>
            <h2 className={H2}>{t(code ? "codeAsked" : holder ? "giveElse" : "giveTo")}</h2>
            {code && people.length === 0 && <p className={SOFT}>{t("codeNobody")}</p>}
            {!code && <SearchBox label={t("find")} value={text} onChange={setText} />}
            {searching && !found && !problem && <LoadingBox className="h-20 rounded-xl bg-secondary" />}
            {problem && (
              <p role="alert" className={PROBLEM}>
                {t(`problem.${problem}`)}
              </p>
            )}
            {searching && found && people.length === 0 && <p className={SOFT}>{t("notFound")}</p>}
            {!code && !searching && data.people.length === 0 && <p className={SOFT}>{t(holder ? "noOther" : "noPeople")}</p>}
            {!code && !searching && !holder && people.length > 0 && !people.some((p) => p.asked) && <p className={SOFT}>{t("nobodyAsks")}</p>}
            <ul className="grid gap-2">
              {people.map((p) => (
                <li key={p.id} className="flex items-center gap-3 rounded-[14px] border border-border bg-card p-3">
                  <span className="min-w-0 flex-1 break-words">
                    <strong className="block text-[17px] leading-6">{nameOf(p)}</strong>
                    <span className="block text-muted-foreground">
                      {pickField(locale, p, "village_unit")}
                    </span>
                    {p.asked && (
                      <span className="block font-semibold text-emerald-800 dark:text-emerald-300">
                        {t("wants", { what: names.item(item, place) })}
                      </span>
                    )}
                    {p.asked && (
                      <span className="block text-base leading-5 text-muted-foreground">
                        {[pickField(locale, place, "module_name"), names.group(item), item.planned_at ? names.time(item.planned_at) : ""]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    )}
                    {p.wants_other && <span className="block text-muted-foreground">{t("wantsOther", { what: which(p.wants_other) })}</span>}
                    {p.scores && (
                      <span className="block font-semibold text-amber-900 dark:text-amber-200">
                        {t("scoresOther", { what: which(p.scores_what) })}
                      </span>
                    )}
                    {p.under_18 && <span className="block font-semibold text-amber-900 dark:text-amber-200">{t("under18")}</span>}
                    {p.plays_then && (
                      <span className="block font-semibold text-amber-900 dark:text-amber-200">{t("playsThen")}</span>
                    )}
                  </span>
                  {!p.scores && button(
                    t(p.asked ? "approve" : "give"),
                    () => void give(p, holder?.id ?? null),
                    cn(p.asked && !p.plays_then ? DARK : LINE, "shrink-0"),
                    `${t(p.asked ? "approve" : "give")}: ${nameOf(p)}`,
                  )}
                </li>
              ))}
            </ul>
          </section>
          {!code && <p className="text-muted-foreground">{t("ends")}</p>}
        </>
      )}
    </div>
  );
}
