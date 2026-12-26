"use client";

import type { ActivityModule, FileCheck } from "@moc-community/api-client";
import { Check, Copy, Download, FileText, Upload } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, Mark, Nothing, PART, SOFT } from "@/components/domain/event-desk/bits";
import { Questions } from "@/components/domain/event-desk/files/questions";
import { ShownGames, ShownLeft } from "@/components/domain/event-desk/files/shown";
import { useFileWords } from "@/components/domain/event-desk/files/words";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { DONE, INPUT, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { deskHref } from "@/lib/event-desk";
import {
  answeredSince,
  asText,
  counted,
  gamesFor,
  missingLines,
  nothingToSave,
  openCards,
  toLookAt,
  unchanged,
  VIEWS,
  type Answers,
  type FileView,
} from "@/lib/events/files";
import { checkFile, getEmptySheet, getGuide, guideText, kept, MOST_BYTES, saveFile, type Given } from "@/lib/events/files-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

interface Problem {
  code: string;
  limit?: number;
}

type Reply = { ok: boolean; status: number; errorBody?: Record<string, unknown> | null };

function problemOf({ status, errorBody }: Reply): Problem {
  if (status === 0) return { code: "offline" };
  if (status === 429) return { code: "too_often" };
  if (status === 401 || status === 403) return { code: "forbidden" };
  if (typeof errorBody?.code === "string") return { code: errorBody.code, limit: Number(errorBody.limit) || undefined };
  return { code: "failed" };
}

/** Copying must begin with the tap itself, also when the text still has to come from the server. */
async function copy(text: Promise<string>): Promise<void> {
  if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
    const blob = text.then((words) => new Blob([words], { type: "text/plain" }));
    await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
    return;
  }
  await navigator.clipboard.writeText(await text);
}

function Copied({ text, get, look }: { text: string; get: () => Promise<string>; look?: "dark" | "line" }) {
  const t = useTranslations("desk.files.help");
  const [state, setState] = React.useState<"" | "done" | "failed">("");
  const now = async () => {
    setState(
      await copy(get()).then(
        () => "done" as const,
        () => "failed" as const,
      ),
    );
  };
  return (
    <>
      <Do look={look} icon={state === "done" ? Check : Copy} onClick={() => void now()}>
        {state === "done" ? t("copied") : text}
      </Do>
      <span role="status" className={state === "failed" ? "w-full font-semibold" : "sr-only"}>
        {state === "failed" ? t("copyFailed") : state === "done" ? t("copied") : ""}
      </span>
    </>
  );
}

function Help({ slug }: { slug: string }) {
  const t = useTranslations("desk.files.help");
  const locale = useLocale();
  const { say } = useEventDesk();
  const got = async (request: ReturnType<typeof getGuide>) => {
    const res = await request;
    if (!res.ok) say(null, t("getFailed"));
  };
  return (
    <section className="space-y-4">
      <h2 className={PART}>{t("title")}</h2>
      <div className={cn(SOFT, "space-y-2.5")}>
        <h3 className="text-[17px] font-bold leading-6">{t("guide")}</h3>
        <p>{t("guideSub")}</p>
        <div className="flex flex-wrap gap-2">
          <Copied look="dark" text={t("copy")} get={() => guideText(slug)} />
          <Do icon={Download} onClick={() => void got(getGuide(slug))}>
            {t("download")}
          </Do>
        </div>
      </div>
      <div className={cn(SOFT, "space-y-2.5")}>
        <h3 className="text-[17px] font-bold leading-6">{t("empty")}</h3>
        <p>{t("emptySub")}</p>
        <Do icon={Download} onClick={() => void got(getEmptySheet(slug, locale))}>
          {t("download")}
        </Do>
      </div>
    </section>
  );
}

/** A file or pasted text: no choice has to be made before it. */
function Chooser({ busy, text, setText, onGiven, onProblem }: {
  busy: boolean;
  text: string;
  setText: (text: string) => void;
  onGiven: (given: { file: File | null; text: string }) => void;
  onProblem: (problem: Problem) => void;
}) {
  const t = useTranslations("desk.files.in");
  const [over, setOver] = React.useState(false);
  const take = async (file: File | undefined) => {
    setOver(false);
    if (!file || busy) return;
    if (file.size > MOST_BYTES) return onProblem({ code: "too_big" });
    try {
      onGiven({ file: await kept(file), text: "" });
    } catch {
      onProblem({ code: "unreadable" });
    }
  };
  return (
    <div className="space-y-4">
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          void take(e.dataTransfer.files[0]);
        }}
        className={cn(
          "flex min-h-36 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border-2 border-dashed bg-card p-5 text-center hover:border-primary has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring",
          over ? "border-primary bg-secondary" : "border-stone-400 dark:border-stone-600",
        )}
      >
        <Upload className="h-7 w-7" aria-hidden="true" />
        <span className="text-lg font-bold">{t(busy ? "checking" : "choose")}</span>
        <span className="text-muted-foreground">{t("kinds")}</span>
        <input
          type="file"
          disabled={busy}
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            void take(file);
            e.target.value = ""; // The same file can be chosen once more.
          }}
        />
      </label>
      <div className="space-y-2">
        <label className="block space-y-1.5">
          <span className="font-bold">{t("paste")}</span>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={6}
            spellCheck={false}
            placeholder={t("pasteExample")}
            className={cn(INPUT, "block py-3 leading-6")}
          />
        </label>
        {text.trim() && (
          <Do look="dark" disabled={busy} onClick={() => onGiven({ file: null, text })} className="w-full sm:w-auto">
            {t(busy ? "checking" : "check")}
          </Do>
        )}
      </div>
    </div>
  );
}

function Counts({ counts }: { counts: FileCheck["counts"] }) {
  const t = useTranslations("desk.files.count");
  const same = unchanged(counts);
  return (
    <p className="flex flex-wrap items-center gap-1.5">
      {counted(counts).map((name) => (
        <Mark key={name} mood={name.endsWith("_new") ? "ok" : "warn"}>
          {t(name, { count: counts[name] })}
        </Mark>
      ))}
      {same > 0 && <Mark>{t("same", { count: same })}</Mark>}
      {counts.left > 0 && <Mark mood="warn">{t("left", { count: counts.left })}</Mark>}
    </p>
  );
}

/** The list below: what changes, what to look at, what was left out, or everything. */
function Shown({ check, saved }: { check: FileCheck; saved: boolean }) {
  const t = useTranslations("desk.files");
  const words = useFileWords();
  const counts = check.counts;
  const numbers: Record<FileView, number> = {
    changes: ["games", "groups", "teams", "entries"].reduce((n, w) => n + (counts[`${w}_new`] ?? 0) + (counts[`${w}_changed`] ?? 0), 0),
    look: toLookAt(check),
    left: missingLines(check.left),
    all: 0,
  };
  const views = VIEWS.filter((v) => v === "all" || v === "changes" || numbers[v] > 0 || (v === "left" && check.left.length > 0));
  const [chosen, setChosen] = React.useState<FileView>("changes");
  const view = views.includes(chosen) ? chosen : "changes";
  const unclear = asText(check, { intro: t("left.intro"), place: words.place, why: words.why, note: words.note });
  const games = gamesFor(check, view);
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {views.map((v) => {
          const name = v === "changes" && saved ? "changed" : v;
          return (
            <Do key={v} look={v === view ? "dark" : "line"} aria-pressed={v === view} onClick={() => setChosen(v)}>
              {numbers[v] ? t(`view.${name}Count`, { count: numbers[v] }) : t(`view.${name}`)}
            </Do>
          );
        })}
      </div>
      {(view === "left" || view === "look") && unclear && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <p className="min-w-0 flex-[1_1_16rem]">{t("left.copySub")}</p>
          <Copied text={t("left.copy")} get={() => Promise.resolve(unclear)} />
        </div>
      )}
      {view === "left" ? (
        <ShownLeft left={check.left} />
      ) : games.length ? (
        <ShownGames key={view} games={games} />
      ) : (
        <Nothing>{t(saved ? "view.nothingSaved" : "view.nothing")}</Nothing>
      )}
    </section>
  );
}

/** Spec 076: a list comes in. First it is only read; what is saved is exactly what was shown. */
export function BringIn({ game, onSaved }: { game: ActivityModule | null; onSaved: () => void }) {
  const t = useTranslations("desk.files");
  const locale = useLocale();
  const { slug, reload } = useEventDesk();
  const [text, setText] = React.useState("");
  const [given, setGiven] = React.useState<Given | null>(null);
  const [check, setCheck] = React.useState<FileCheck | null>(null);
  // The answers the last check knew, and those of this moment. Saving needs the first ones.
  const [asked, setAsked] = React.useState<Answers>({});
  const [answers, setAnswers] = React.useState<Answers>({});
  const [busy, setBusy] = React.useState<"" | "check" | "save">("");
  const [problem, setProblem] = React.useState<Problem | null>(null);
  const [saved, setSaved] = React.useState(false);
  // After a save without an answer nobody knows what the site has: it must be read again first.
  const [unsure, setUnsure] = React.useState(false);
  const top = React.useRef<HTMLDivElement>(null);

  const show = (next: FileCheck, said: Answers) => {
    setCheck(next);
    setAsked(said);
    setAnswers(said);
    setUnsure(false);
    top.current?.scrollIntoView({ block: "start" });
  };
  const look = async (what: Given, said: Answers) => {
    setBusy("check");
    setProblem(null);
    const res = await orOffline(checkFile(slug, what, said, locale));
    setBusy("");
    if (!res.ok || !res.data) return setProblem(problemOf(res));
    setGiven(what);
    setSaved(false);
    show(res.data, said);
  };
  const save = async () => {
    if (!given || !check) return;
    setBusy("save");
    setProblem(null);
    const res = await orOffline(saveFile(slug, given, asked, check.seal, locale));
    setBusy("");
    if (res.ok && res.data) {
      show(res.data, asked);
      setSaved(true);
      setText("");
      onSaved();
      await reload();
      return;
    }
    const now = res.status === 409 ? (res.errorBody?.check as FileCheck | undefined) : undefined;
    if (now) show(now, asked);
    if (res.status === 0 || res.status >= 500) {
      setUnsure(true);
      return setProblem({ code: "unsure" });
    }
    setProblem(problemOf(res));
  };
  const again = () => {
    setGiven(null);
    setCheck(null);
    setAsked({});
    setAnswers({});
    setProblem(null);
    setSaved(false);
    setUnsure(false);
  };

  const trouble = problem && (
    <p role="alert" className={PROBLEM}>
      {t(t.has(`error.${problem.code}`) ? `error.${problem.code}` : "error.failed", { limit: problem.limit ?? 0 })}
    </p>
  );

  if (!check || !given) {
    return (
      <div ref={top} className="grid gap-x-10 gap-y-7 lg:grid-cols-[minmax(0,1.42fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          <p>{t("in.lead")}</p>
          {game && (
            <p className={cn(SOFT, "flex flex-wrap items-center gap-x-3 gap-y-2")}>
              <span className="min-w-0 flex-[1_1_14rem]">{t("in.onlyGame", { game: pickField(locale, game, "name") })}</span>
              <Go href={deskHref(slug, "files")}>{t("in.allGames")}</Go>
            </p>
          )}
          {trouble}
          <Chooser
            busy={busy !== ""}
            text={text}
            setText={setText}
            onProblem={setProblem}
            onGiven={(what) => void look({ ...what, game: game?.id ?? "" }, {})}
          />
        </div>
        <Help slug={slug} />
      </div>
    );
  }

  const open = openCards(check.questions, answers);
  const waits = answeredSince(check.questions, answers) || unsure;
  const nothing = nothingToSave(check.counts);
  const goOn = (
    <Do look="dark" disabled={busy !== ""} onClick={() => void look(given, answers)} className="w-full sm:w-auto">
      {t(busy === "check" ? "in.checking" : unsure ? "check.again" : "check.goOn")}
    </Do>
  );
  return (
    <div ref={top} className="scroll-mt-20 space-y-6">
      <section className={cn(SOFT, "space-y-3")}>
        <div className="flex flex-wrap items-center gap-3">
          <FileText className="h-6 w-6 shrink-0" aria-hidden="true" />
          <h2 className={cn(PART, "min-w-0 flex-[1_1_12rem] break-words")}>{check.file.name || t("check.pasted")}</h2>
          <Do onClick={again}>{t(saved ? "check.next" : "check.another")}</Do>
        </div>
        <Counts counts={check.counts} />
        {check.file.unused.length > 0 && <p className="break-words">{t("check.unused", { columns: check.file.unused.join(", ") })}</p>}
        {check.file.nameless.length > 0 && (
          <p className="break-words font-semibold">
            {t("check.nameless", { count: check.file.nameless.length, columns: check.file.nameless.join(", ") })}
          </p>
        )}
        {check.file.private.length > 0 && <p className="break-words">{t("check.private", { columns: check.file.private.join(", ") })}</p>}
        {saved ? (
          <div role="status" className={cn(DONE, "space-y-2.5")}>
            <p>{t("saved.title")}</p>
            <div className="flex flex-wrap gap-2">
              <Go href={deskHref(slug, "games")}>{t("saved.games")}</Go>
              <Go href={deskHref(slug, "files", { part: "past" })}>{t("saved.back")}</Go>
            </div>
          </div>
        ) : (
          <>
            {trouble}
            {open > 0 ? (
              <p role="status" className="font-semibold">
                {t("check.stillOpen", { count: open })} {t("check.notSaved")}
              </p>
            ) : waits ? (
              goOn
            ) : nothing ? (
              <p role="status" className="font-semibold">
                {t("check.nothing")}
              </p>
            ) : (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <Do look="dark" icon={Check} disabled={busy !== ""} onClick={() => void save()} className="min-h-14 w-full px-8 sm:w-auto">
                  {t(busy === "save" ? "check.saving" : "check.save")}
                </Do>
                <p role="status">{t(busy === "save" ? "check.savingLong" : "check.notSaved")}</p>
              </div>
            )}
          </>
        )}
      </section>
      {!saved && (
        <Questions questions={check.questions} answers={answers} onAnswers={setAnswers}>
          {open === 0 && waits && goOn}
        </Questions>
      )}
      <Shown check={check} saved={saved} />
    </div>
  );
}
