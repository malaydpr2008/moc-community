"use client";

import type { NewsKind, NewsSubject } from "@moc-community/api-client";
import { Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, INPUT, LINE } from "@/components/domain/news/bits";
import { SearchBox } from "@/components/domain/search-box";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { EMPTY, findStories, FREE, type NewsDraft } from "@/lib/events/news";
import { findNewsPeople } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FEW = 5;
const TYPING_MS = 350;

/** Participants whose name or village was typed. The ready stories are here already, so they are found at once. */
function usePeople(slug: string, typed: string): NewsSubject[] {
  const [found, setFound] = React.useState<{ typed: string; people: NewsSubject[] }>({ typed: "", people: [] });
  const asked = typed.trim();
  React.useEffect(() => {
    if (asked.length < 2) return;
    let active = true;
    const timer = setTimeout(async () => {
      const res = await orOffline(findNewsPeople(slug, asked));
      if (active && res.ok && res.data) setFound({ typed: asked, people: res.data.subjects });
    }, TYPING_MS);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [slug, asked]);
  return found.typed === asked ? found.people : [];
}

/**
 * "What is it about?" The site has the stories ready, with names, score and headline, those that nobody told yet first.
 * Something else is a nice moment or a notice.
 */
export function ChooseStory({
  slug,
  subjects,
  draft,
  onChange,
}: {
  slug: string;
  subjects: NewsSubject[];
  draft: NewsDraft;
  /** Another subject begins with the words of the site again. */
  onChange: (draft: NewsDraft) => void;
}) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [typed, setTyped] = React.useState("");
  const [all, setAll] = React.useState(false);
  const people = usePeople(slug, typed);
  const box = React.useRef<HTMLElement>(null);

  const games = subjects.filter((s) => s.type === "game");
  const ready = subjects.filter((s) => s.type !== "game");
  const found = findStories(ready, typed);
  const shown = all || typed.trim() ? found : found.slice(0, FEW);
  const { kind, subject } = draft;
  const kindName = (one: NewsKind) => t(`kind.${one}`);

  const choose = (next: NewsDraft) => {
    onChange(next);
    setTyped("");
    // A long list has just become one line, or the other way round.
    requestAnimationFrame(() => {
      box.current?.scrollIntoView({ block: "start" });
      box.current?.focus({ preventScroll: true });
    });
  };

  /** What the name above it does not say already. */
  const words = (s: NewsSubject, name: string) => {
    const valueOf = (place: string) => pickField(locale, s.values.find((v) => v.place === place), "text");
    const about = [s.stories[0]?.kind === "COMING" && kindName("COMING"), s.type === "entry" && kindName("MOMENT"), valueOf("game"), valueOf("group"), pickField(locale, s, "round_label")];
    return [...about.filter((word) => word && !name.includes(word)), s.score, s.at && dayAndTime(locale, s.at)].filter(Boolean).join(" · ");
  };
  const nameOf = (s: NewsSubject) => pickField(locale, s.stories[0], "heading") || pickField(locale, s, "title");
  const row = "flex min-h-14 w-full items-center gap-2.5 rounded-[10px] px-3.5 py-2.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  const story = (s: NewsSubject) => (
    <li key={s.key}>
      <button type="button" onClick={() => choose({ kind: s.stories[0].kind, subject: s, own: {} })} className={cn(row, LINE)}>
        <span className="min-w-0 flex-1">
          <span className="block break-words text-[17px] font-bold leading-6">{nameOf(s)}</span>
          <span className="block break-words text-muted-foreground">{words(s, nameOf(s))}</span>
          {s.told && (
            <span className="flex items-center gap-1.5 font-semibold text-success dark:text-emerald-400">
              <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
              {t("told")}
            </span>
          )}
        </span>
      </button>
    </li>
  );
  const chip = (on: boolean) => cn(BUTTON, "min-h-13 px-3.5 text-base", on ? DARK : LINE);

  return (
    <section ref={box} tabIndex={-1} aria-label={t("step1")} className="scroll-mt-20 space-y-3 outline-none">
      <h2 className="font-heading text-xl font-bold">{t("step1")}</h2>
      {kind ? (
        <>
          <button type="button" onClick={() => choose(EMPTY)} className={cn(row, DARK)}>
            <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
            <span className="min-w-0 flex-1">
              <span className="block break-words text-[17px] font-bold leading-6">
                {subject && subject.type !== "game" ? pickField(locale, subject, "title") : kindName(kind)}
              </span>
              {subject && subject.type !== "game" && <span className="block break-words opacity-80">{words(subject, pickField(locale, subject, "title"))}</span>}
            </span>
            <span className="shrink-0 text-base font-semibold underline">{t("changeIt")}</span>
          </button>
          {subject && subject.type !== "game" && subject.stories.length > 1 && (
            <div role="group" aria-label={t("howTold")} className="flex flex-wrap items-center gap-2">
              <span className="w-full font-semibold">{t("howTold")}</span>
              {subject.stories.map((one) => (
                <button key={one.kind} type="button" aria-pressed={one.kind === kind} onClick={() => onChange({ kind: one.kind, subject, own: {} })} className={chip(one.kind === kind)}>
                  {kindName(one.kind)}
                </button>
              ))}
            </div>
          )}
          {FREE.includes(kind) && subject?.type !== "entry" && games.length > 0 && (
            <label className="block space-y-1.5">
              <span className="font-semibold">{t("aboutGame")}</span>
              <select
                value={subject?.id ?? ""}
                onChange={(e) => onChange({ ...draft, line: undefined, subject: games.find((g) => g.id === e.target.value) ?? null })}
                className={cn(INPUT, "min-h-13")}
              >
                <option value="">{t("noGame")}</option>
                {games.map((g) => (
                  <option key={g.id} value={g.id}>
                    {pickField(locale, g, "title")}
                  </option>
                ))}
              </select>
            </label>
          )}
        </>
      ) : (
        <>
          <p className="text-muted-foreground">{t(ready.length ? "readyHint" : "noReady")}</p>
          <SearchBox label={t("find")} value={typed} onChange={setTyped} />
          <ul className="space-y-2">
            {shown.map(story)}
            {people.map(story)}
          </ul>
          {typed.trim() !== "" && !shown.length && !people.length && <p className="rounded-xl bg-secondary p-4">{t("nothingFound")}</p>}
          {shown.length < found.length && (
            <button type="button" onClick={() => setAll(true)} className={cn(BUTTON, "min-h-12 px-0 text-base underline")}>
              {t("showAll", { count: found.length })}
            </button>
          )}
          <div className="space-y-2 pt-1">
            <h3 className="text-[17px] font-bold">{t("somethingElse")}</h3>
            <div className="flex flex-wrap gap-2">
              {FREE.map((one) => (
                <button key={one} type="button" onClick={() => choose({ ...EMPTY, kind: one })} className={chip(false)}>
                  {kindName(one)}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
