"use client";

import type { NewsDecision, NewsDesk as Desk, NewsDeskPost } from "@moc-community/api-client";
import { ArrowLeft, Check, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, DARK, INPUT, LINE, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { WaitingNewsList } from "@/components/domain/news/waiting-news-list";
import { TextLink } from "@/components/domain/site/plain-list";
import { useSync } from "@/components/domain/sync-provider";
import { Switch } from "@/components/ui/switch";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { BODY_MAX, HEADING_MAX, headline } from "@/lib/events/news";
import { changeNews, decideNews, fetchNewsDesk, newsPhotoPath } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** Spec 013: news to look at, what is posted, and for a writer what became of their own news. */
export function NewsDesk({ slug }: { slug: string }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const signedIn = useSignedIn(`/work/events/${slug}/news`);
  const { newsItems } = useSync();
  const [data, setData] = React.useState<Desk | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const [problem, setProblem] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [editing, setEditing] = React.useState<{ id: string; heading: string; body: string } | null>(null);
  const onPhone = newsItems.length;

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchNewsDesk(slug));
    if (res.ok && res.data) setData(res.data);
    setTrouble(res.ok ? null : troubleOf(res.status));
  }, [slug]);

  React.useEffect(() => {
    if (!signedIn) return;
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
    // `onPhone`: news that has just left the phone is now in the list.
  }, [signedIn, load, onPhone]);

  if (!signedIn) return null;

  const act = async (request: ReturnType<typeof decideNews>) => {
    setBusy(true);
    setProblem("");
    const res = await orOffline(request);
    setBusy(false);
    if (res.ok && res.data) {
      setData(res.data);
      setEditing(null);
      return;
    }
    const code = String(res.errorBody?.code ?? "");
    setProblem(res.status === 0 ? "offline" : code);
    if (code === "changed") void load();
  };
  const decide = (post: NewsDeskPost, decision: NewsDecision) => void act(decideNews(post.id, decision, post.version));

  const posts = data?.posts ?? [];
  const waiting = posts.filter((p) => p.state === "WAITING");
  const others = posts.filter((p) => p.state !== "WAITING");

  const card = (post: NewsDeskPost) => {
    const { title, small } = headline(post, locale);
    const writer = pickField(locale, post, "author");
    const edit = editing?.id === post.id ? editing : null;
    const decides = Boolean(data?.can_post);
    return (
      <li key={post.id} className="space-y-3 rounded-[14px] border border-border bg-card p-3.5">
        {post.photo !== "NONE" && post.state !== "REFUSED" && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={newsPhotoPath(post.id, true)}
            alt={t("photoAlt")}
            loading="lazy"
            className={cn("min-h-40 w-full rounded-lg bg-secondary object-contain", post.state === "WAITING" ? "max-h-96" : "max-h-52")}
          />
        )}
        <div className="space-y-1">
          <p className="font-semibold text-muted-foreground">
            {[
              pickField(locale, post, "game") || t(`kind.${post.kind}`),
              decides && writer ? t("from", { name: writer }) : "",
              dayAndTime(locale, post.posted_at ?? post.created_at),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {small && <p className="break-words font-semibold">{small}</p>}
          <h3 className="break-words font-heading text-xl font-bold leading-7">{title}</h3>
          {post.body && !edit && <p className="whitespace-pre-line break-words">{post.body}</p>}
        </div>

        {!(decides && post.state === "WAITING") && (
          <p className="font-semibold">{t(`state.${post.state}`)}</p>
        )}
        {!post.ready && <p className={PROBLEM}>{t("notReady")}</p>}

        {edit && (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              void act(changeNews(post.id, post.version, { heading: edit.heading.trim(), body: edit.body.trim() }));
            }}
          >
            <label className="block space-y-1.5">
              <span className="font-semibold">{t("heading")}</span>
              <input
                autoFocus
                value={edit.heading}
                maxLength={HEADING_MAX}
                onChange={(e) => setEditing({ ...edit, heading: e.target.value })}
                className={cn(INPUT, "min-h-13")}
              />
            </label>
            <label className="block space-y-1.5">
              <span className="font-semibold">{t("body")}</span>
              <textarea
                rows={4}
                value={edit.body}
                maxLength={BODY_MAX}
                onChange={(e) => setEditing({ ...edit, body: e.target.value })}
                className={cn(INPUT, "py-3 leading-6")}
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button type="submit" disabled={busy} className={cn(BUTTON, DARK)}>
                {t("save")}
              </button>
              <button type="button" onClick={() => setEditing(null)} className={cn(BUTTON, LINE)}>
                {t("cancel")}
              </button>
            </div>
          </form>
        )}

        {decides && !edit && post.state !== "REFUSED" && (
          <>
            {post.photo !== "NONE" && (
              <label className="flex min-h-14 cursor-pointer items-center justify-between gap-3">
                <span>
                  <span className="block text-[17px] font-semibold">{t("everyone")}</span>
                  <span className="block text-muted-foreground">{t("everyoneHint")}</span>
                </span>
                <Switch
                  checked={post.photo === "EVERYONE"}
                  disabled={busy}
                  aria-label={t("everyone")}
                  onCheckedChange={(on) => void act(changeNews(post.id, post.version, { photo_public: on }))}
                />
              </label>
            )}
            {post.state === "WAITING" && (
              <button
                type="button"
                disabled={busy || !post.ready}
                onClick={() => decide(post, "POST")}
                className={cn(BUTTON, "min-h-15 w-full bg-primary text-primary-foreground hover:bg-primary-strong")}
              >
                <Check className="h-5 w-5" strokeWidth={3} aria-hidden="true" />
                {t("postIt")}
              </button>
            )}
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => setEditing({ id: post.id, heading: post.heading, body: post.body })}
                className={cn(BUTTON, LINE, "px-2 text-base")}
              >
                {t("changeWords")}
              </button>
              {post.state === "WAITING" ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm(t("confirmRefuse"))) decide(post, "REFUSE");
                  }}
                  className={cn(BUTTON, LINE, "px-2 text-base")}
                >
                  {t("doNotPost")}
                </button>
              ) : (
                <button type="button" disabled={busy} onClick={() => decide(post, post.state === "POSTED" ? "HIDE" : "SHOW")} className={cn(BUTTON, LINE, "px-2 text-base")}>
                  {t(post.state === "POSTED" ? "takeDown" : "showAgain")}
                </button>
              )}
            </div>
          </>
        )}
        {post.state === "POSTED" && <TextLink href={`/events/${slug}/news/${post.id}`}>{t("seeIt")}</TextLink>}
      </li>
    );
  };

  return (
    <div className="mx-auto max-w-xl space-y-6 pb-10">
      <header>
        <Link
          href="/work"
          className="desk-back inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("workspace")}
        </Link>
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        {data && <p className="text-muted-foreground">{pickField(locale, data, "event_title")}</p>}
      </header>

      {trouble !== "denied" && (
        <Link href={`/work/events/${slug}/news/new`} className={cn(BUTTON, DARK, "w-full")}>
          <Plus className="h-5 w-5" aria-hidden="true" />
          {t("write")}
        </Link>
      )}
      {trouble && (
        <p role="alert" className={PROBLEM}>
          {t(`trouble.${trouble}`)}
        </p>
      )}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(t.has(`refused.${problem}`) ? `refused.${problem}` : "refused.failed")}
        </p>
      )}
      {!data && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {onPhone > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading text-xl font-bold">{t("onPhoneTitle")}</h2>
          <WaitingNewsList />
        </section>
      )}

      {data && (
        <>
          {(waiting.length > 0 || data.can_post) && (
            <section className="space-y-3">
              <h2 className="font-heading text-xl font-bold">{t(data.can_post ? "toLookAt" : "yoursWait", { count: waiting.length })}</h2>
              {waiting.length ? <ul className="space-y-3">{waiting.map(card)}</ul> : <p className="rounded-xl bg-secondary p-4">{t("nothingWaits")}</p>}
            </section>
          )}
          {data.can_post && <AlertsCard slug={slug} purpose={t("alerts")} />}
          {others.length > 0 && (
            <section className="space-y-3">
              <h2 className="font-heading text-xl font-bold">{t(data.can_post ? "earlier" : "yours")}</h2>
              <ul className="space-y-3">{others.map(card)}</ul>
            </section>
          )}
          {data.can_change_lines && <TextLink href="/work/news-lines">{t("lines.title")}</TextLink>}
        </>
      )}
    </div>
  );
}
