"use client";

import type { NewsKind, PunchLine } from "@moc-community/api-client";
import { ArrowLeft, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, INPUT, LINE, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { KINDS, LINE_MAX, lineParts, lineProblem, PLACES, type Place } from "@/lib/events/news";
import { addPunchLine, changePunchLine, fetchPunchLines } from "@/lib/events/news-api";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

interface Form {
  /** Empty for a new line. */
  id: string;
  text: string;
  text_hi: string;
}

/** Spec 013 FR-013: the ready lines are data, and an admin decides what people can tap. */
export function PunchLines() {
  const t = useTranslations("news");
  const signedIn = useSignedIn("/work/news-lines");
  const [lines, setLines] = React.useState<PunchLine[] | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const [problem, setProblem] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [kind, setKind] = React.useState<NewsKind>("WINNER");
  const [form, setForm] = React.useState<Form | null>(null);
  const boxes = { text: React.useRef<HTMLInputElement>(null), text_hi: React.useRef<HTMLInputElement>(null) };
  const last = React.useRef<"text" | "text_hi">("text");

  React.useEffect(() => {
    if (!signedIn) return;
    void orOffline(fetchPunchLines()).then((res) => {
      if (res.ok && res.data) setLines(res.data);
      else setTrouble(troubleOf(res.status));
    });
  }, [signedIn]);

  if (!signedIn) return null;

  const save = async (request: ReturnType<typeof addPunchLine>) => {
    setBusy(true);
    setProblem("");
    const res = await orOffline(request);
    setBusy(false);
    const saved = res.data;
    if (!res.ok || !saved) {
      setProblem(res.status === 0 ? "offline" : String(res.errorBody?.code ?? "failed"));
      return;
    }
    setLines((before) =>
      before?.some((l) => l.id === saved.id) ? before.map((l) => (l.id === saved.id ? saved : l)) : [...(before ?? []), saved],
    );
    setForm(null);
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    const words = { text: form.text.trim(), text_hi: form.text_hi.trim() };
    const wrong = lineProblem(kind, words.text, words.text_hi);
    if (wrong) return setProblem(wrong);
    void save(form.id ? changePunchLine(form.id, words) : addPunchLine({ kind, ...words }));
  };

  /** Puts a name where the writer is, in the box used last. */
  const insert = (place: Place) => {
    if (!form) return;
    const box = boxes[last.current].current;
    const text = form[last.current];
    const [from, to] = [box?.selectionStart ?? text.length, box?.selectionEnd ?? text.length];
    const piece = `{${place}}`;
    setForm({ ...form, [last.current]: (text.slice(0, from) + piece + text.slice(to)).slice(0, LINE_MAX) });
    box?.focus();
    requestAnimationFrame(() => {
      box?.setSelectionRange(from + piece.length, from + piece.length);
    });
  };

  const colored = (text: string) =>
    lineParts(text).map((part, i) =>
      part.place ? (
        <span key={i} className="rounded bg-amber-100 px-1.5 text-amber-950 dark:bg-amber-900/60 dark:text-amber-50">
          {t.has(`place.${part.text}`) ? t(`place.${part.text}`) : part.text}
        </span>
      ) : (
        part.text
      ),
    );

  const box = (key: "text" | "text_hi") => (
    <label className="block space-y-1.5">
      <span className="font-semibold">{t(`lines.${key}`)}</span>
      <input
        ref={boxes[key]}
        lang={key === "text" ? "en" : "hi"}
        value={form?.[key] ?? ""}
        maxLength={LINE_MAX}
        onFocus={() => (last.current = key)}
        onChange={(e) => {
          setProblem("");
          setForm((f) => f && { ...f, [key]: e.target.value });
        }}
        className={cn(INPUT, "min-h-13")}
      />
    </label>
  );

  const editor = form && (
    <form onSubmit={submit} className="space-y-3 rounded-[14px] border border-border bg-card p-3.5">
      {PLACES[kind].length > 0 && (
        <div className="space-y-2">
          <p className="text-muted-foreground">{t("lines.tapName")}</p>
          <div className="flex flex-wrap gap-2">
            {PLACES[kind].map((place) => (
              <button
                key={place}
                type="button"
                // The box keeps the cursor, so the name goes to the right spot.
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => insert(place)}
                className="min-h-12 rounded-lg bg-amber-100 px-3.5 text-base font-semibold text-amber-950 hover:bg-amber-200 dark:bg-amber-900/60 dark:text-amber-50"
              >
                {t(`place.${place}`)}
              </button>
            ))}
          </div>
        </div>
      )}
      {box("text")}
      {box("text_hi")}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(t.has(`refused.${problem}`) ? `refused.${problem}` : "refused.failed")}
        </p>
      )}
      <div className="grid grid-cols-2 gap-2">
        <button type="submit" disabled={busy} className={cn(BUTTON, DARK)}>
          {t("save")}
        </button>
        <button type="button" onClick={() => setForm(null)} className={cn(BUTTON, LINE)}>
          {t("cancel")}
        </button>
      </div>
    </form>
  );

  const open = (next: Form) => {
    setProblem("");
    last.current = "text";
    setForm(next);
  };

  return (
    <div className="mx-auto max-w-xl space-y-5 pb-10">
      <header>
        <Link
          href="/work"
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("workspace")}
        </Link>
        <h1 className="font-heading text-2xl font-bold">{t("lines.title")}</h1>
        <p className="text-muted-foreground">{t("lines.lead")}</p>
      </header>

      {trouble && (
        <p role="alert" className={PROBLEM}>
          {t(`trouble.${trouble}`)}
        </p>
      )}
      {!lines && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {lines && (
        <>
          <div role="group" aria-label={t("filter.label")} className="flex flex-wrap gap-2">
            {KINDS.map((k) => (
              <button
                key={k}
                type="button"
                aria-pressed={k === kind}
                onClick={() => {
                  setKind(k);
                  setForm(null);
                }}
                className={cn(BUTTON, "min-h-12 px-3.5 text-base", k === kind ? DARK : LINE)}
              >
                {t(`kind.${k}`)}
              </button>
            ))}
          </div>
          {problem && !form && (
            <p role="alert" className={PROBLEM}>
              {t(t.has(`refused.${problem}`) ? `refused.${problem}` : "refused.failed")}
            </p>
          )}
          <ul className="divide-y divide-border">
            {lines
              .filter((l) => l.kind === kind)
              .map((l) =>
                form?.id === l.id ? (
                  <li key={l.id} className="py-3">
                    {editor}
                  </li>
                ) : (
                  <li key={l.id} className="space-y-2 py-3">
                    <div className={cn("space-y-1 leading-7", !l.in_use && "text-muted-foreground")}>
                      <p lang="en" className="break-words text-[17px] font-bold">
                        {colored(l.text)}
                      </p>
                      <p lang="hi" className="break-words text-[17px]">
                        {colored(l.text_hi)}
                      </p>
                      {!l.in_use && <p className="text-base font-semibold">{t("lines.hidden")}</p>}
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void save(changePunchLine(l.id, { in_use: !l.in_use }))}
                        className={cn(BUTTON, LINE, "min-h-12 text-base")}
                      >
                        {t(l.in_use ? "lines.hide" : "lines.show")}
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => open({ id: l.id, text: l.text, text_hi: l.text_hi })}
                        className={cn(BUTTON, LINE, "min-h-12 text-base")}
                      >
                        {t("changeIt")}
                      </button>
                    </div>
                  </li>
                ),
              )}
          </ul>
          {form?.id === "" ? (
            editor
          ) : (
            <button type="button" onClick={() => open({ id: "", text: "", text_hi: "" })} className={cn(BUTTON, DARK, "w-full")}>
              <Plus className="h-5 w-5" aria-hidden="true" />
              {t("lines.add")}
            </button>
          )}
          <p className="text-muted-foreground">{t("lines.hint")}</p>
        </>
      )}
    </div>
  );
}
