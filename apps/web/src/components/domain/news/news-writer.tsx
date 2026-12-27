"use client";

import type { NewsWriting } from "@moc-community/api-client";
import { ArrowLeft, Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, DONE, LINE, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { ChoosePhotos, fromSite, letGo, putPhoto, type ChosenPhoto } from "@/components/domain/news/choose-photos";
import { ChooseStory } from "@/components/domain/news/choose-story";
import { EmptyLanguage, LanguageSwitch, WordFields } from "@/components/domain/news/word-fields";
import { ShareButton } from "@/components/domain/ShareButton";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  afterSending,
  draftFrom,
  EMPTY,
  FREE,
  headline,
  intoPlace,
  missing,
  storyNow,
  tagOf,
  WORDS,
  type Language,
  type NewsDraft,
  type Story,
} from "@/lib/events/news";
import { addNewsPhoto, fetchNewsWriting, sendNews, type NewsAbout } from "@/lib/events/news-api";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const TITLE = "font-heading text-xl font-bold";
const UUID = /^[0-9a-f-]{36}$/i;

interface Outcome {
  id: string;
  state: "posted" | "waits";
  title: string;
  small: string;
  /** Photos that did not go through. The story itself is sent. */
  left: ChosenPhoto[];
  problem: string;
}

function keep(key: string, draft: NewsDraft | null) {
  try {
    if (draft?.kind) sessionStorage.setItem(key, JSON.stringify(draft));
    else sessionStorage.removeItem(key);
  } catch {
    // The words are only not kept when the page closes.
  }
}

/** What another page has asked for in the address: this match, the winners of this group, this photo. */
function askedFor(): NewsAbout {
  const query = new URLSearchParams(window.location.search);
  const about: NewsAbout = {};
  for (const name of ["match", "group", "photo"] as const) {
    const id = query.get(name);
    if (id && UUID.test(id)) about[name] = id;
  }
  return about;
}

/** The problem with an answer of the server, or "" when the news is there. */
function problemOf(res: { status: number; errorBody?: { code?: unknown } | null }): string {
  const next = afterSending(res.status, typeof res.errorBody?.code === "string" ? res.errorBody.code : undefined);
  return next === "sent" ? "" : typeof next === "object" ? next.refused : "not_sent";
}

/** One after the other, so that they stand in their order. Those that the server did not take come back. */
async function sendPhotos(id: string, photos: readonly ChosenPhoto[]): Promise<{ left: ChosenPhoto[]; problem: string }> {
  for (const [i, photo] of photos.entries()) {
    const form = new FormData();
    form.set("id", photo.id);
    putPhoto(form, photo);
    const problem = problemOf(await orOffline(addNewsPhoto(id, form)));
    if (problem) return { left: photos.slice(i), problem };
  }
  return { left: [], problem: "" };
}

/**
 * Spec 080: tap a story, add a photo, send. The site has written it already, in both languages and with its links.
 * Whoever wants changes the words.
 */
export function NewsWriter({ slug }: { slug: string }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const signedIn = useSignedIn(`/work/events/${slug}/news/new`);
  const [data, setData] = React.useState<NewsWriting | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const [draft, setDraft] = React.useState<NewsDraft>(EMPTY);
  const [photos, setPhotos] = React.useState<ChosenPhoto[]>([]);
  /** Who may see the photos: everybody, unless whoever sends them says no (ADR 0027). */
  const [everyone, setEveryone] = React.useState(true);
  const [lang, setLang] = React.useState<Language>(locale === "hi" ? "hi" : "en");
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const [done, setDone] = React.useState<Outcome | null>(null);
  const draftKey = `news-draft:${slug}`;
  const sending = React.useRef<string | null>(null);
  const topRef = React.useRef<HTMLDivElement>(null);

  const load = React.useCallback(
    async (about: NewsAbout) => {
      const res = await orOffline(fetchNewsWriting(slug, about));
      setTrouble(res.ok ? null : troubleOf(res.status));
      if (!res.ok || !res.data) return;
      const { subjects, start } = res.data;
      setData(res.data);
      setDraft((now) => {
        const asked = subjects.find((s) => s.key === start && s.key !== now.subject?.key);
        if (asked) return { ...EMPTY, kind: asked.stories[0].kind, subject: asked };
        // With the names and the score of now.
        const fresh = subjects.find((s) => s.key === now.subject?.key);
        return fresh?.stories.some((s) => s.kind === now.kind) ? { ...now, subject: fresh } : now;
      });
    },
    [slug],
  );

  React.useEffect(() => {
    if (!signedIn) return;
    const about = askedFor();
    setDraft(draftFrom(sessionStorage.getItem(draftKey)));
    // "Use in news" at a photo of a participant: it is here already, as if it was chosen.
    if (about.photo) setPhotos([fromSite(about.photo)]);
    void load(about);
  }, [signedIn, draftKey, load]);

  // The photos are only in this page until they are sent.
  const held = React.useRef<ChosenPhoto[]>([]);
  held.current = done?.left.length ? done.left : photos;
  React.useEffect(() => () => held.current.forEach(letGo), []);
  const unsent = photos.length > 0 || Boolean(done?.left.length);
  React.useEffect(() => {
    if (!unsent) return;
    const ask = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [unsent]);

  const change = (next: NewsDraft) => {
    setProblem("");
    setDraft(next);
    keep(draftKey, next);
  };

  if (!signedIn) return null;

  const { kind, subject } = draft;
  const free = FREE.includes(kind || "WINNER");
  const lines = data?.lines ?? [];
  const story = storyNow(draft, lines);
  const lack = missing(draft, story, photos.length > 0);
  const atOnce = Boolean(data?.can_post || data?.at_once);

  const send = async () => {
    if (lack) return;
    setBusy(true);
    setProblem("");
    // The same id when it is sent again: after a lost answer the site knows it, and posts it once.
    const id = (sending.current ??= generateUuidV4());
    const now = storyNow({ ...draft, own: intoPlace(draft.own) }, lines);
    const [first, ...others] = photos;
    const form = new FormData();
    form.set("id", id);
    form.set("kind", kind);
    if (now.line) form.set("line", now.line.id);
    if (subject) {
      form.set("subject_type", subject.type);
      form.set("subject_id", subject.id);
    }
    for (const word of WORDS) {
      if (now.siteWords.includes(word)) form.append("site_words", word);
      else if (now[word].trim()) form.set(word, now[word].trim());
    }
    form.set("photo_public", String(everyone));
    if (first) putPhoto(form, first);
    const res = await orOffline(sendNews(slug, form));
    const refused = problemOf(res);
    if (refused || !res.data) {
      setBusy(false);
      setProblem(refused || "not_sent");
      return;
    }
    const rest = await sendPhotos(id, others);
    setBusy(false);
    sending.current = null;
    photos.filter((photo) => !rest.left.includes(photo)).forEach(letGo);
    setDone({ id, state: atOnce ? "posted" : "waits", ...headline(res.data, locale), ...rest });
    setDraft(EMPTY);
    keep(draftKey, null);
    setPhotos([]);
    setEveryone(true);
    setOpen(false);
    window.scrollTo({ top: 0 });
    topRef.current?.focus();
    // The next story is ready then, and this one is marked.
    void load({});
  };

  const sendLeft = async () => {
    if (!done) return;
    setBusy(true);
    const rest = await sendPhotos(done.id, done.left);
    setBusy(false);
    done.left.filter((photo) => !rest.left.includes(photo)).forEach(letGo);
    setDone({ ...done, ...rest });
  };

  const said = (code: string) => t(t.has(`refused.${code}`) ? `refused.${code}` : "refused.failed");
  const row = (on: boolean) =>
    cn(
      "flex min-h-13 w-full items-center gap-2.5 rounded-[10px] px-3.5 py-2.5 text-left text-base font-semibold leading-6 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
      on ? DARK : LINE,
    );
  const own = Object.keys(draft.own).length > 0;

  return (
    <div className="mx-auto max-w-xl space-y-7 pb-10">
      <header>
        <Link
          href={`/work/events/${slug}/news`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("title")}
        </Link>
        <h1 className="font-heading text-2xl font-bold">{t("write")}</h1>
        {data && <p className="text-muted-foreground">{pickField(locale, data, "event_title")}</p>}
      </header>

      {trouble && !data && (
        <p role="alert" className={PROBLEM}>
          {t(`trouble.${trouble}`)}
        </p>
      )}
      {!data && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {data && done && (
        <div ref={topRef} tabIndex={-1} role="status" className="space-y-4 focus:outline-none">
          <div className={cn(DONE, "flex items-start gap-2.5 text-[17px]")}>
            <Check className="h-6 w-6 shrink-0" strokeWidth={3} aria-hidden="true" />
            <div className="min-w-0">
              <p>{t(`sent.${done.state}`)}</p>
              <p className="break-words font-semibold">{done.title}</p>
            </div>
          </div>
          {done.left.length > 0 && (
            <div className={cn(PROBLEM, "space-y-2")}>
              <p>{t("photosLeft", { count: done.left.length })}</p>
              <p className="font-normal">{said(done.problem)}</p>
              <button type="button" disabled={busy} onClick={() => void sendLeft()} className={cn(BUTTON, DARK, "w-full")}>
                {t(busy ? "sending" : "sendAgain")}
              </button>
            </div>
          )}
          {done.state === "posted" && (
            <>
              <Link href={`/events/${slug}/news/${done.id}`} className={cn(BUTTON, LINE, "w-full")}>
                {t("seeIt")}
              </Link>
              <ShareButton look="invite" className="w-full" title={done.title} text={done.small} path={`/events/${slug}/news/${done.id}`} />
            </>
          )}
          <button type="button" onClick={() => setDone(null)} className={cn(BUTTON, DARK, "w-full")}>
            {t("another")}
          </button>
        </div>
      )}

      {data && !done && (
        <>
          <ChooseStory
            slug={slug}
            subjects={data.subjects}
            draft={draft}
            onChange={(next) => {
              // Another story, or none: its words are not open yet.
              if (next.kind !== kind || next.subject?.key !== subject?.key) setOpen(false);
              change(next);
            }}
          />

          {kind && (
            <>
              <ChoosePhotos
                photos={photos}
                onChange={setPhotos}
                offered={subject?.photos ?? []}
                everyone={everyone}
                onEveryone={setEveryone}
              />

              <section className="-mx-4 space-y-4 bg-secondary px-4 py-5 sm:mx-0 sm:rounded-xl">
                <div>
                  <h2 className={TITLE}>{t("step3")}</h2>
                  <p className="text-muted-foreground">{t(free ? "step3Own" : "step3Ready")}</p>
                </div>
                <LanguageSwitch lang={lang} onLang={setLang} />
                {(free || open) && (
                  <>
                    <WordFields base={story} hint={free} own={draft.own} onOwn={(words) => change({ ...draft, own: words })} lang={lang} onLang={setLang} />
                    {story.lines.length > 0 && (
                      <div role="group" aria-label={t("readyLine")} className="space-y-2">
                        <p className="font-semibold">{t("readyLine")}</p>
                        {story.lines.map((one) => {
                          const on = one.id === story.line?.id;
                          return (
                            <button key={one.id} type="button" aria-pressed={on} onClick={() => change({ ...draft, line: on ? "" : one.id })} className={row(on)}>
                              {on && <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />}
                              <span className="min-w-0 break-words">{lang === "hi" ? one.line_hi : one.line}</span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                    {own && !free && (
                      <button type="button" onClick={() => change({ ...draft, line: undefined, own: {} })} className={cn(BUTTON, "min-h-12 px-0 text-base underline")}>
                        {t("siteWords")}
                      </button>
                    )}
                  </>
                )}
                <EmptyLanguage words={story} />
                <Preview draft={draft} story={story} lang={lang} photo={photos[0]?.url} more={photos.length - 1} />
                {!free && !open && (
                  <button type="button" onClick={() => setOpen(true)} className={cn(BUTTON, LINE, "w-full")}>
                    {t("changeWords")}
                  </button>
                )}
              </section>
            </>
          )}

          <div className="space-y-3">
            {problem && (
              <p role="alert" className={PROBLEM}>
                {said(problem)}
              </p>
            )}
            {kind && (
              <button
                type="button"
                disabled={busy || lack !== null}
                onClick={() => void send()}
                className={cn(
                  BUTTON,
                  "min-h-15 w-full",
                  lack ? "bg-secondary text-foreground disabled:opacity-100" : "bg-primary text-primary-foreground hover:bg-primary-strong",
                )}
              >
                {t(busy ? "sending" : lack ? `lack.${lack}` : atOnce ? "post" : "send")}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}

/** The story as its page shows it, in the language that is open above it. */
function Preview({ draft, story, lang, photo, more }: { draft: NewsDraft; story: Story; lang: Language; photo?: string; more: number }) {
  const t = useTranslations("news");
  if (!draft.kind) return null;
  const { title, small } = headline({ ...story, line: story.line?.line, line_hi: story.line?.line_hi }, lang);
  const text = pickField(lang, story, "body");
  const game = draft.subject?.values.find((v) => v.place === "game");
  return (
    <div className="space-y-2.5 rounded-xl bg-card p-3.5">
      <p className="text-muted-foreground">{t("preview")}</p>
      <p className="font-bold text-primary">{tagOf({ kind: draft.kind, game: game?.text ?? "", game_hi: game?.text_hi ?? "" }, lang, (kind) => t(`kind.${kind}`))}</p>
      <div lang={lang} className="space-y-2.5">
        <p className="break-words font-heading text-[22px] font-extrabold leading-tight">{title || "…"}</p>
        {small && <p className="break-words text-[17px] leading-7">{small}</p>}
      </div>
      {photo && (
        <div className="relative">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={photo} alt={t("photoAlt")} className="max-h-96 w-full rounded-lg bg-secondary object-contain" />
          {more > 0 && <span className="absolute bottom-2 right-2 rounded-lg bg-stone-900/75 px-2.5 py-1 font-bold text-white">+{more}</span>}
        </div>
      )}
      {text && (
        <p lang={lang} className="whitespace-pre-line break-words text-[17px] leading-7">
          {text}
        </p>
      )}
    </div>
  );
}
