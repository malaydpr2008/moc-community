"use client";

import type { FileQuestion } from "@moc-community/api-client";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, PART, Pick, SOFT } from "@/components/domain/event-desk/bits";
import { useFileWords } from "@/components/domain/event-desk/files/words";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { answerTo, askedOnce, openCards, takeSuggestions, type Answers, type SameQuestion } from "@/lib/events/files";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** More than these stand better in a list that opens. */
const AS_BUTTONS = 5;
/** So many choices that nobody has to make, or people, stand open; more are folded. */
const FREE_OPEN = 3;
/** So many names are said when one answer is for all of them. */
const NAMES_SAID = 6;

function useTitle(): (q: FileQuestion) => string {
  const t = useTranslations("desk.files.ask");
  return ({ kind, about }) => {
    const words = {
      name: [about.name, about.differs && `(${about.differs})`].filter(Boolean).join(" "),
      game: about.game ?? "",
      group: about.group ?? "",
      team: about.team ?? "",
      count: about.count ?? 0,
      combined: about.combined ?? 0,
      limit: about.limit ?? 0,
    };
    return t(about.name || (kind !== "game" && kind !== "group") ? kind : `${kind}None`, words);
  };
}

/** What the question is about, in small: where the name stands, or whom it is about. */
function About({ q }: { q: FileQuestion }) {
  const t = useTranslations("desk.files.ask");
  const words = useFileWords();
  const { about, lines, count, kind } = q;
  if (kind === "missing" || kind === "withdrawn") {
    const more = (about.count ?? 0) - (about.names?.length ?? 0);
    return (
      <p className="break-words text-muted-foreground">
        {(about.names ?? []).join(", ")}
        {more > 0 && ` ${t("more", { count: more })}`}
      </p>
    );
  }
  if (kind === "details") {
    const people = about.people ?? [];
    return (
      <>
        <p>{t("detailsGone")}</p>
        <details open={people.length <= FREE_OPEN || undefined} className="group">
          <summary className="inline-flex min-h-12 cursor-pointer list-none items-center gap-1.5 font-semibold underline-offset-4 hover:underline">
            {t("who")}
            <ChevronDown className="h-5 w-5 group-open:rotate-180" aria-hidden="true" />
          </summary>
          <ul className="space-y-1">
            {people.map((p, n) => (
              <li key={n} className="break-words">
                <span className="font-semibold">{p.name}</span>: {p.fields.map(words.field).join(", ")}
              </li>
            ))}
          </ul>
        </details>
      </>
    );
  }
  if (!lines.length) return null;
  const more = count - lines.length;
  return (
    <ul className="text-muted-foreground">
      {lines.map((l, n) => (
        <li key={n} className="break-words">
          {words.place(l)}
          {l.text && `: ${l.text}`}
        </li>
      ))}
      {more > 0 && <li>{t("more", { count: more })}</li>}
    </ul>
  );
}

function One({ q, answer, onAnswer }: { q: FileQuestion; answer: string; onAnswer: (value: string) => void }) {
  const t = useTranslations("desk.files");
  const locale = useLocale();
  const title = useTitle()(q);
  const text = (c: FileQuestion["choices"][number]) =>
    c.name || c.name_hi ? [pick(locale, c.name, c.name_hi), c.note].filter(Boolean).join(" · ") : t(`choice.${q.kind}_${c.value}`);
  const hinted = (value: string) => value === q.suggest && q.needed;
  // The suggestion comes first. Of many games only it is a button; the others stand in a list.
  const known = q.choices.filter((c) => c.name || c.name_hi);
  const listed = q.choices.length > AS_BUTTONS ? known.filter((c) => c.value !== q.suggest) : [];
  const buttons = q.choices.filter((c) => !listed.includes(c)).sort((a, b) => Number(hinted(b.value)) - Number(hinted(a.value)));
  return (
    <li className="space-y-2.5 rounded-xl border border-border bg-card p-3.5">
      <h3 className="break-words text-[17px] font-bold leading-6">{title}</h3>
      <About q={q} />
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {buttons.map((c) => (
          <button
            key={c.value}
            type="button"
            aria-pressed={answer === c.value}
            onClick={() => onAnswer(c.value)}
            className={cn(BUTTON, "min-h-12 break-words py-2.5 leading-5", answer === c.value ? DARK : LINE)}
          >
            {hinted(c.value) ? t("ask.suggested", { name: text(c) }) : text(c)}
          </button>
        ))}
        {listed.length > 0 && (
          <Pick
            label={title}
            value={listed.some((c) => c.value === answer) ? answer : ""}
            onChange={(value) => value && onAnswer(value)}
            options={[{ value: "", text: t("ask.choose") }, ...listed.map((c) => ({ value: c.value, text: text(c) }))]}
            className="sm:max-w-xs"
          />
        )}
      </div>
      {/* Of three lines two can be one person. No answer says that; the file can. */}
      {q.kind === "person" && q.count > 2 && q.choices.some((c) => c.value === "apart") && (
        <p className="break-words text-muted-foreground">{t("ask.onlySome")}</p>
      )}
    </li>
  );
}

/** One answer for many questions that differ only by the name; each can still be decided alone. */
function Many({ what, questions, answers, onAnswers, children }: {
  what: SameQuestion;
  questions: readonly FileQuestion[];
  answers: Answers;
  onAnswers: (answers: Answers) => void;
  /** The single questions. */
  children: React.ReactNode;
}) {
  const t = useTranslations("desk.files");
  const all =
    what === "limit"
      ? ["enter", "leave"].map((value) => ({ text: t(`choice.limit_${value}`), of: () => value }))
      : [{ text: t(`ask.yes.${what}`), of: (q: FileQuestion) => q.suggest }];
  const more = questions.length - NAMES_SAID;
  return (
    <li className="space-y-2.5 rounded-xl border border-border bg-card p-3.5">
      <h3 className="break-words text-[17px] font-bold leading-6">{t(`ask.many.${what}`, { count: questions.length })}</h3>
      <p className="break-words text-muted-foreground">
        {questions
          .slice(0, NAMES_SAID)
          .map((q) => q.about.name)
          .join(", ")}
        {more > 0 && ` ${t("ask.more", { count: more })}`}
      </p>
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {all.map(({ text, of }, n) => {
          const chosen = questions.every((q) => answerTo(q, answers) === of(q));
          return (
            <button
              key={n}
              type="button"
              aria-pressed={chosen}
              onClick={() => onAnswers({ ...answers, ...Object.fromEntries(questions.map((q) => [q.id, of(q)])) })}
              className={cn(BUTTON, "min-h-12 break-words py-2.5 leading-5", chosen ? DARK : LINE)}
            >
              {n === 0 ? t("ask.suggested", { name: text }) : text}
            </button>
          );
        })}
      </div>
      <details className="group/each">
        <summary className="inline-flex min-h-12 cursor-pointer list-none items-center gap-1.5 font-semibold underline-offset-4 hover:underline">
          {t("ask.each")}
          <ChevronDown className="h-5 w-5 group-open/each:rotate-180" aria-hidden="true" />
        </summary>
        {children}
      </details>
    </li>
  );
}

/** What a person has to decide. Nothing is put somewhere by a guess. */
export function Questions({
  questions,
  answers,
  onAnswers,
  children,
}: {
  questions: readonly FileQuestion[];
  answers: Answers;
  onAnswers: (answers: Answers) => void;
  /** The button that goes on, below the last question. */
  children: React.ReactNode;
}) {
  const t = useTranslations("desk.files.ask");
  // What the last check knew stays below in one line; what is new stands open.
  const settled = questions.filter((q) => q.needed && q.answer);
  const open = questions.filter((q) => q.needed && !q.answer);
  const free = questions.filter((q) => !q.needed);
  const missing = free.filter((q) => q.kind === "missing");
  const hinted = openCards(
    open.filter((q) => q.suggest),
    answers,
  );
  const allMissing = (value: string) => ({
    look: missing.every((q) => answerTo(q, answers) === value) ? ("dark" as const) : ("line" as const),
    onClick: () => onAnswers({ ...answers, ...Object.fromEntries(missing.map((q) => [q.id, value])) }),
  });
  const one = (q: FileQuestion) => (
    <One key={q.id} q={q} answer={answerTo(q, answers)} onAnswer={(value) => onAnswers({ ...answers, [q.id]: value })} />
  );
  const list = (some: readonly FileQuestion[]) => {
    const { many, single } = askedOnce(some);
    return (
      <ul className="space-y-3">
        {single.map(one)}
        {many.map((group) => (
          <Many key={group.what} {...group} answers={answers} onAnswers={onAnswers}>
            <ul className="space-y-3 pt-1">{group.questions.map(one)}</ul>
          </Many>
        ))}
      </ul>
    );
  };
  const cards = (some: readonly FileQuestion[]) => openCards(some, {});
  if (!questions.length) return null;
  return (
    <section className="space-y-3">
      {open.length > 0 && (
        <>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className={cn(PART, "min-w-0 flex-[1_1_14rem]")}>{t("title", { count: cards(open) })}</h2>
            {hinted > 1 && <Do onClick={() => onAnswers(takeSuggestions(questions, answers))}>{t("all", { count: hinted })}</Do>}
          </div>
          {list(open)}
        </>
      )}
      {free.length > 0 && (
        <Folded title={t("free", { count: free.length })} sub={t("freeSub")} open={free.length <= FREE_OPEN}>
          {missing.length > 1 && (
            <div className="flex flex-wrap gap-2 pb-3">
              <Do {...allMissing("keep")}>{t("allStay")}</Do>
              <Do {...allMissing("out")}>{t("allLeave")}</Do>
            </div>
          )}
          {list(free)}
        </Folded>
      )}
      {settled.length > 0 && <Folded title={t("settled", { count: cards(settled) })}>{list(settled)}</Folded>}
      {children}
    </section>
  );
}

function Folded({ title, sub, open, children }: { title: string; sub?: string; open?: boolean; children: React.ReactNode }) {
  return (
    <details open={open || undefined} className={cn(SOFT, "group/fold")}>
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2">
        <span className="min-w-0 flex-1">
          <span className="block text-[17px] font-bold leading-6">{title}</span>
          {sub && <span className="block">{sub}</span>}
        </span>
        <ChevronDown className="h-5 w-5 shrink-0 group-open/fold:rotate-180" aria-hidden="true" />
      </summary>
      <div className="pt-3">{children}</div>
    </details>
  );
}
