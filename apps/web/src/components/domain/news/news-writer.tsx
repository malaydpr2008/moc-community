"use client";

import type { NewsKind, NewsSubject, NewsWriting } from "@moc-community/api-client";
import { ArrowLeft, Camera, Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { BUTTON, DARK, DONE, INPUT, LINE, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { ShareButton } from "@/components/domain/ShareButton";
import { useSync } from "@/components/domain/sync-provider";
import { Switch } from "@/components/ui/switch";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { compressReceiptImage } from "@/lib/events/image-compress";
import { ABOUT, BODY_MAX, HEADING_MAX, KINDS, headline, linesFor, missing, subjectsFor } from "@/lib/events/news";
import { fetchNewsWriting } from "@/lib/events/news-api";
import { localDb } from "@/lib/offline/db";
import { generateUuidV4, getMeta, setMeta } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const TITLE = "font-heading text-xl font-bold";
const FEW = 5;
// Without "image/*": the iPhone then hands over a JPEG instead of its own format.
const PHOTOS = "image/jpeg,image/png,image/webp";

interface Words {
  kind: NewsKind;
  subject: string;
  line: string;
  heading: string;
  body: string;
}
const EMPTY: Words = { kind: "WINNER", subject: "", line: "", heading: "", body: "" };

/** Some phones close the page while the camera is open: the words then come back. */
function readDraft(key: string): Words {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) ?? "null") as Partial<Words> | null;
    return saved && KINDS.includes(saved.kind as NewsKind) ? { ...EMPTY, ...saved } : EMPTY;
  } catch {
    return EMPTY;
  }
}

type Outcome = { id: string; state: "posted" | "waits" | "phone"; title: string; text: string };

/** Spec 013 story 7: tap, photo, tap, send. */
export function NewsWriter({ slug }: { slug: string }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const signedIn = useSignedIn(`/work/events/${slug}/news/new`);
  const { session } = useAuth();
  const { sendNewsNow } = useSync();
  const [data, setData] = React.useState<NewsWriting | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const [words, setWords] = React.useState<Words>(EMPTY);
  const [photo, setPhoto] = React.useState<{ file: File; url: string } | null>(null);
  const [everyone, setEveryone] = React.useState(false);
  const [all, setAll] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const [done, setDone] = React.useState<Outcome | null>(null);
  const draftKey = `news-draft:${slug}`;
  const topRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    if (!signedIn) return;
    let active = true;
    setWords(readDraft(draftKey));
    const key = `news_write:${slug}`;
    void (async () => {
      // What was there last time comes first, so the page also works without internet.
      const saved = await getMeta<NewsWriting | null>(key, null);
      if (active && saved) setData((now) => now ?? saved);
      const res = await orOffline(fetchNewsWriting(slug));
      if (!active) return;
      if (res.ok && res.data) {
        setData(res.data);
        setTrouble(null);
        void setMeta(key, res.data);
      } else if (!saved || troubleOf(res.status) === "denied") {
        setData(null);
        setTrouble(troubleOf(res.status));
      }
    })();
    return () => {
      active = false;
    };
  }, [signedIn, slug, draftKey]);

  React.useEffect(() => {
    if (!photo) return;
    return () => URL.revokeObjectURL(photo.url);
  }, [photo]);

  const change = (next: Partial<Words>) => {
    setProblem("");
    setWords((before) => {
      const now = { ...before, ...next };
      try {
        sessionStorage.setItem(draftKey, JSON.stringify(now));
      } catch {
        // The words are only not kept when the page closes.
      }
      return now;
    });
  };

  if (!signedIn) return null;

  const { kind } = words;
  const choices = subjectsFor(kind, data?.subjects ?? []);
  const subject = choices.find((s) => s.id === words.subject) ?? null;
  const lines = linesFor(kind, subject, data?.lines ?? [], locale);
  const line = lines.find((l) => l.id === words.line) ?? lines[0] ?? null;
  const lack = missing({ ...words, subject, line: line?.id ?? null, hasPhoto: photo !== null });
  const valueOf = (s: NewsSubject, place: string) => {
    const value = s.values.find((v) => v.place === place);
    return value ? pickField(locale, value, "text") : "";
  };
  const where = (s: NewsSubject) =>
    [valueOf(s, "game"), valueOf(s, "group"), pickField(locale, s, "round_label")].filter(Boolean).join(", ");
  const shown = headline({ heading: words.heading, line: line?.text ?? "", line_hi: line?.text ?? "" }, locale);

  const takePhoto = async (input: HTMLInputElement) => {
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    setProblem("");
    try {
      const small = await compressReceiptImage(file);
      setPhoto({ file: small, url: URL.createObjectURL(small) });
    } catch (error) {
      setProblem(error instanceof Error && error.message === "file_too_large" ? "file_too_large" : "invalid_image");
    }
  };

  const send = async () => {
    if (lack || !line || !session.profile?.id) return;
    setBusy(true);
    setProblem("");
    const id = generateUuidV4();
    try {
      // Always on the phone first (constitution, principle 1). It leaves the phone when it has arrived.
      await localDb.news_outbox.add({
        id,
        festival_slug: slug,
        author_id: session.profile.id,
        kind,
        line: line.id,
        subject_type: subject?.type ?? "",
        subject_id: subject?.id ?? "",
        heading: words.heading.trim(),
        body: words.body.trim(),
        photo_public: Boolean(data?.can_post) && everyone && photo !== null,
        photo: photo ? await photo.file.arrayBuffer() : null,
        photo_type: photo?.file.type ?? "",
        title: shown.title,
        created_at: new Date().toISOString(),
        status: "QUEUED",
        error: "",
      });
    } catch {
      setBusy(false);
      setProblem("phone_full");
      return;
    }
    await sendNewsNow();
    const left = await localDb.news_outbox.get(id);
    setBusy(false);
    if (left?.status === "REFUSED") {
      // The writer is still here and can put it right, so it need not wait on the phone.
      await localDb.news_outbox.delete(id);
      await sendNewsNow();
      setProblem(left.error);
      return;
    }
    setDone({ id, state: left ? "phone" : data?.can_post || data?.at_once ? "posted" : "waits", title: shown.title, text: shown.small });
    setWords(EMPTY);
    setPhoto(null);
    setEveryone(false);
    try {
      sessionStorage.removeItem(draftKey);
    } catch {
      // Nothing to do.
    }
    window.scrollTo({ top: 0 });
    topRef.current?.focus();
  };

  const chip = (on: boolean) => cn(BUTTON, "min-h-13 px-3.5 text-base", on ? DARK : LINE);
  const row = (on: boolean) =>
    cn(
      "flex min-h-14 w-full items-center gap-2.5 rounded-[10px] px-3.5 py-2.5 text-left text-[17px] font-semibold leading-6 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
      on ? DARK : LINE,
    );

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
        <h1 className="font-heading text-2xl font-bold">{t("newNews")}</h1>
        {data && <p className="text-muted-foreground">{pickField(locale, data, "event_title")}</p>}
      </header>

      {trouble && (
        <p role="alert" className={PROBLEM}>
          {t(`trouble.${trouble}`)}
        </p>
      )}
      {!data && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {data && done && (
        <div ref={topRef} tabIndex={-1} role="status" className="space-y-4 focus:outline-none">
          <p className={cn(DONE, "flex items-center gap-2.5 text-[17px]")}>
            <Check className="h-6 w-6 shrink-0" strokeWidth={3} aria-hidden="true" />
            {t(`sent.${done.state}`)}
          </p>
          {done.state === "posted" && (
            <>
              <Link href={`/events/${slug}/news/${done.id}`} className={cn(BUTTON, LINE, "w-full")}>
                {t("seeIt")}
              </Link>
              <ShareButton look="invite" className="w-full" title={done.title} text={done.text} path={`/events/${slug}/news/${done.id}`} />
            </>
          )}
          <button type="button" onClick={() => setDone(null)} className={cn(BUTTON, DARK, "w-full")}>
            {t("another")}
          </button>
        </div>
      )}

      {data && !done && (
        <>
          <section className="space-y-3">
            <h2 className={TITLE}>{t("step1")}</h2>
            <div role="group" aria-label={t("step1")} className="flex flex-wrap gap-2">
              {KINDS.map((k) => (
                <button key={k} type="button" aria-pressed={k === kind} onClick={() => change({ kind: k, line: "" })} className={chip(k === kind)}>
                  {t(`kind.${k}`)}
                </button>
              ))}
            </div>
            {ABOUT[kind].length > 0 && (
              <div className="space-y-2">
                <h3 className="text-[17px] font-bold">{t(kind === "STAGE" ? "whichPerformance" : "whichMatch")}</h3>
                {choices.length === 0 && <p className="rounded-xl bg-secondary p-4">{t(kind === "STAGE" ? "noPerformance" : "noResult")}</p>}
                {(subject ? [subject] : all ? choices : choices.slice(0, FEW)).map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    aria-pressed={s === subject}
                    onClick={() => change({ subject: s === subject ? "" : s.id, line: "" })}
                    className={row(s === subject)}
                  >
                    {s === subject && <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />}
                    <span className="min-w-0 flex-1">
                      <span className="block break-words">{pickField(locale, s, "title")}</span>
                      <span className="block break-words text-base font-normal opacity-80">
                        {[where(s), valueOf(s, "score")].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                    {s === subject && <span className="shrink-0 text-base underline">{t("changeIt")}</span>}
                  </button>
                ))}
                {!subject && !all && choices.length > FEW && (
                  <button type="button" onClick={() => setAll(true)} className={cn(BUTTON, "min-h-12 px-0 text-base underline")}>
                    {t("showAll", { count: choices.length })}
                  </button>
                )}
              </div>
            )}
          </section>

          <section className="space-y-3">
            <h2 className={TITLE}>{t("step2")}</h2>
            {kind === "NOTICE" && <p className="text-muted-foreground">{t("noPhotoNeeded")}</p>}
            {photo && (
              <p role="status" className="flex items-center gap-2 font-semibold text-success">
                <Check className="h-5 w-5" strokeWidth={3} aria-hidden="true" />
                {t("photoAdded")}
              </p>
            )}
            <div className="grid grid-cols-[1.6fr_1fr] gap-2">
              <PhotoInput camera onPick={takePhoto} className={cn(BUTTON, photo ? LINE : DARK)}>
                <Camera className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t("takePhoto")}
              </PhotoInput>
              <PhotoInput onPick={takePhoto} className={cn(BUTTON, LINE)}>
                {t("choosePhoto")}
              </PhotoInput>
            </div>
            {photo && kind === "NOTICE" && (
              <button type="button" onClick={() => setPhoto(null)} className={cn(BUTTON, "min-h-12 px-0 text-base underline")}>
                {t("removePhoto")}
              </button>
            )}
            {photo && data.can_post && (
              <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3">
                <span>
                  <span className="block text-[17px] font-semibold">{t("everyone")}</span>
                  <span className="block text-muted-foreground">{t("everyoneHint")}</span>
                </span>
                <Switch checked={everyone} onCheckedChange={setEveryone} aria-label={t("everyone")} />
              </label>
            )}
          </section>

          <section className="space-y-3">
            <div>
              <h2 className={TITLE}>{t("step3")}</h2>
              <p className="text-muted-foreground">{t(ABOUT[kind].length === 0 ? "step3Plain" : subject ? "step3Hint" : "step3First")}</p>
            </div>
            <div role="group" aria-label={t("step3")} className="space-y-2">
              {lines.map((l) => (
                <button key={l.id} type="button" aria-pressed={l === line} onClick={() => change({ line: l.id })} className={row(l === line)}>
                  {l === line && <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />}
                  <span className="min-w-0 break-words">{l.text}</span>
                </button>
              ))}
            </div>
            {lines.length === 0 && (subject || ABOUT[kind].length === 0) && <p className="rounded-xl bg-secondary p-4">{t("noLine")}</p>}
          </section>

          <section className="space-y-3">
            <div>
              <h2 className={TITLE}>{t("step4")}</h2>
              <p className="text-muted-foreground">{t(kind === "NOTICE" && !photo ? "step4Notice" : "step4Hint")}</p>
            </div>
            <label className="block space-y-1.5">
              <span className="font-semibold">{t("heading")}</span>
              <input
                value={words.heading}
                maxLength={HEADING_MAX}
                onChange={(e) => change({ heading: e.target.value })}
                className={cn(INPUT, "min-h-13")}
              />
            </label>
            <label className="block space-y-1.5">
              <span className="font-semibold">{t("body")}</span>
              <textarea
                value={words.body}
                maxLength={BODY_MAX}
                rows={3}
                onChange={(e) => change({ body: e.target.value })}
                className={cn(INPUT, "py-3 leading-6")}
              />
            </label>
          </section>

          <section className="-mx-4 space-y-3 bg-secondary px-4 py-5 sm:mx-0 sm:rounded-xl">
            <h2 className="font-heading text-lg font-bold">{t("preview")}</h2>
            <div className="space-y-2 rounded-xl bg-card p-3">
              {photo ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={photo.url} alt={t("photoAlt")} className="max-h-96 w-full rounded-lg bg-secondary object-contain" />
              ) : (
                kind !== "NOTICE" && (
                  <div className="flex aspect-[4/3] items-center justify-center rounded-lg bg-secondary font-semibold text-muted-foreground">
                    {t("yourPhoto")}
                  </div>
                )
              )}
              <p>
                <span className="font-bold text-primary">{(subject && valueOf(subject, "game")) || t(`kind.${kind}`)}</span>{" "}
                <span className="text-muted-foreground">{t("now")}</span>
              </p>
              {shown.small && <p className="break-words font-semibold text-muted-foreground">{shown.small}</p>}
              <p className="break-words font-heading text-[22px] font-extrabold leading-tight">{shown.title || "…"}</p>
              {words.body.trim() && <p className="whitespace-pre-line break-words text-[17px] leading-7">{words.body.trim()}</p>}
            </div>
          </section>

          <div className="space-y-3">
            {problem && (
              <p role="alert" className={PROBLEM}>
                {t(t.has(`refused.${problem}`) ? `refused.${problem}` : "refused.failed")}
              </p>
            )}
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
              {t(busy ? "sending" : lack ? `lack.${lack}` : data.can_post || data.at_once ? "post" : "send")}
            </button>
            <p className="text-muted-foreground">{t("offlineHint")}</p>
          </div>
        </>
      )}
    </div>
  );
}

function PhotoInput({
  camera = false,
  onPick,
  className,
  children,
}: {
  camera?: boolean;
  onPick: (input: HTMLInputElement) => Promise<void>;
  className: string;
  children: React.ReactNode;
}) {
  return (
    <label className={cn(className, "cursor-pointer focus-within:ring-2 focus-within:ring-ring")}>
      <input
        type="file"
        accept={PHOTOS}
        {...(camera ? { capture: "environment" as const } : {})}
        onChange={(e) => void onPick(e.currentTarget)}
        className="sr-only"
      />
      {children}
    </label>
  );
}
