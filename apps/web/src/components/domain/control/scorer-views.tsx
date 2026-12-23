"use client";

import type { ControlItem, ControlPlace, MatchScorers, Scorer, ScorerChoice } from "@moc-community/api-client";
import { Printer, QrCode } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MatchCode } from "@/components/domain/control/match-code";
import { ScorerLine } from "@/components/domain/control/scorer-line";
import { CARD, Choice, H2, Head, MAIN, Said, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { ShareButton } from "@/components/domain/ShareButton";
import { Switch } from "@/components/ui/switch";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchMatchScorers, giveMatch, takeMatchBack } from "@/lib/events/control-api";
import { timeInWords } from "@/lib/events/event-home";
import { askedFor, forScorers, giveAnswer, hasNextHere, withoutScorer, type GiveAnswer } from "@/lib/events/scoring";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** Another admin may give a match at the same time, so an open page asks again. */
const AGAIN_MS = 10_000;
/** Somebody stands here with the phone in the hand. */
const CODE_AGAIN_MS = 3_000;

/** All matches that are not over, to give them away before the day begins. */
export function ScorersView({
  slug,
  places,
  noMatch,
  said,
  onBack,
  onPick,
}: {
  slug: string;
  places: ControlPlace[];
  /** People who want to score and chose no match yet. */
  noMatch: number;
  /** What was done last on the page of a match. */
  said: string;
  onBack: () => void;
  onPick: (id: string) => void;
}) {
  const t = useTranslations("control.scorer");
  const names = useNames();
  const free = withoutScorer(places);
  const asked = askedFor(places);
  const [picked, setShow] = React.useState<"asked" | "free" | "all" | null>(null);
  const show = picked ?? (asked ? "asked" : "free");
  const list = forScorers(places, show);
  return (
    <div className="space-y-4">
      <Head title={t("title")} onBack={onBack} />
      {said && <Said text={said} />}
      <Choice
        label={t("title")}
        columns={3}
        value={show}
        onPick={setShow}
        options={[
          { value: "asked", text: t("askedTab", { count: asked }) },
          { value: "free", text: t("free", { count: free }) },
          { value: "all", text: t("all") },
        ]}
      />
      {noMatch > 0 && (
        <div className={cn(SOFT, "space-y-2")}>
          <p>{t("noMatchYet", { count: noMatch })}</p>
          <Link href={`/work/events/${slug}/volunteers`} className={cn(BUTTON, LINE, "min-h-12 w-full")}>
            {t("seeThem")}
          </Link>
        </div>
      )}
      {list.length === 0 && <p className={SOFT}>{t(show === "asked" ? "noneAsked" : show === "free" ? "noneFree" : "noMatches")}</p>}
      {list.map(({ place, items }) => (
        <section key={place.key} className="space-y-2">
          <h2 className={H2}>{names.place(place)}</h2>
          <ul className="grid gap-2 sm:grid-cols-2">
            {items.map((i) => (
              <li key={i.id} className={cn(CARD, "space-y-2")}>
                <p>
                  <strong className="block break-words text-[17px] leading-6">{names.item(i, place)}</strong>
                  <span className="text-muted-foreground">
                    {[names.group(i), i.planned_at ? names.time(i.planned_at) : ""].filter(Boolean).join(" · ")}
                  </span>
                </p>
                <ScorerLine item={i} about={names.item(i, place)} onOpen={() => onPick(i.id)} />
              </li>
            ))}
          </ul>
        </section>
      ))}
      <Link href={`/work/events/${slug}/print-match-codes`} className={cn(BUTTON, LINE, "w-full")}>
        <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("printCodes")}
      </Link>
    </div>
  );
}

type Tried = { person: ScorerChoice | null; instead: string | null };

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
}) {
  const t = useTranslations("control.scorer");
  const tc = useTranslations("control");
  const locale = useLocale();
  const names = useNames();
  const [data, setData] = React.useState<MatchScorers | null>(null);
  const [answer, setAnswer] = React.useState<(GiveAnswer & { tried: Tried }) | null>(null);
  const [next, setNext] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const box = React.useRef<HTMLDivElement>(null);
  const id = item.id;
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

  const give = async (person: ScorerChoice | null, instead: string | null, sure = false) => {
    setBusy(true);
    const res = await orOffline(
      giveMatch(slug, id, { member_id: person?.id ?? null, instead_of: instead, sure, also_next: next }),
    );
    setBusy(false);
    if (!res.ok || !res.data) {
      setAnswer({ ...giveAnswer(res.status, res.errorBody), tried: { person, instead } });
      void load();
      return;
    }
    const count = res.data.item_ids.length;
    onSaid(person ? t("given", { name: nameOf(person), count }) : t("givenMe", { count }));
  };

  const takeBack = async (holder: Scorer) => {
    setBusy(true);
    const res = await orOffline(takeMatchBack(slug, id, holder.id));
    setBusy(false);
    if (res.ok) return onSaid(t("tookBack", { name: nameOf(holder) }));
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
  const people = (data?.people ?? []).filter((p) => !code || p.asked);
  const triedName = answer?.tried.person ? nameOf(answer.tried.person) : "";

  // Whoever scanned the code stands above it: the admin must not have to scroll to them.
  return (
    <div className="flex flex-col gap-4">
      <Head title={t(code ? "codeTitle" : "who")} sub={names.place(place)} onBack={onBack} />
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
            {!code && data.people.length === 0 && (
              <div className={cn(SOFT, "space-y-3")}>
                <p>{t(holder ? "noOther" : "noPeople")}</p>
                <Link href={`/work/events/${slug}/volunteers`} className={cn(BUTTON, LINE, "w-full")}>
                  {tc("volunteers")}
                </Link>
              </div>
            )}
            {!code && people.length > 0 && hasNextHere(place, id) && (
              <label className="flex min-h-13 items-center gap-3 rounded-xl bg-secondary p-3.5">
                <span className="min-w-0 flex-1">
                  <strong className="block">{t("alsoNext")}</strong>
                  <span className="text-muted-foreground">{t("alsoNextHint")}</span>
                </span>
                <Switch checked={next} onCheckedChange={setNext} aria-label={t("alsoNext")} />
              </label>
            )}
            <ul className="grid gap-2">
              {people.map((p) => (
                <li key={p.id} className="flex items-center gap-3 rounded-[14px] border border-border bg-card p-3">
                  <span className="min-w-0 flex-1 break-words">
                    <strong className="block text-[17px] leading-6">{nameOf(p)}</strong>
                    <span className="block text-muted-foreground">
                      {[pickField(locale, p, "village_unit"), p.has ? t("hasMatches", { count: p.has }) : ""]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                    {p.asked && <span className="block font-semibold text-emerald-800 dark:text-emerald-300">{t("wants")}</span>}
                    {p.under_18 && <span className="block font-semibold text-amber-900 dark:text-amber-200">{t("under18")}</span>}
                    {(p.plays_then || p.scores_then) && (
                      <span className="block font-semibold text-amber-900 dark:text-amber-200">
                        {t(p.plays_then ? "playsThen" : "scoresThen")}
                      </span>
                    )}
                  </span>
                  {button(
                    t(p.asked ? "approve" : "give"),
                    () => void give(p, holder?.id ?? null),
                    cn(p.asked && !p.plays_then && !p.scores_then ? DARK : LINE, "shrink-0"),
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
