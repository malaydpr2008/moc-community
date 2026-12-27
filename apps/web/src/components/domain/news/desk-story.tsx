"use client";

import type { NewsDecision, NewsDesk, NewsDeskPost, NewsPin } from "@moc-community/api-client";
import { Check, ChevronDown, Pin } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, LINE, PROBLEM } from "@/components/domain/news/bits";
import { StoryChange } from "@/components/domain/news/story-change";
import { ShareButton } from "@/components/domain/ShareButton";
import { TextLink } from "@/components/domain/site/plain-list";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { headline, tagOf } from "@/lib/events/news";
import { changeNews, decideNews, newsPhotoPath, pinNews } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const PINS: readonly NewsPin[] = ["TODAY", "TOMORROW", "EVENT"];
const HALF = cn(BUTTON, LINE, "px-2 text-base");

/** The words in one language, as readers get them. */
function Told({ post, locale, title: withTitle = true }: { post: NewsDeskPost; locale: string; title?: boolean }) {
  const { title, small } = headline(post, locale);
  const text = pickField(locale, post, "body");
  return (
    <div lang={locale} className="space-y-1 empty:hidden">
      {withTitle && <h3 className="break-words font-heading text-xl font-bold leading-7">{title}</h3>}
      {small && <p className="break-words font-semibold">{small}</p>}
      {text && <p className="whitespace-pre-line break-words">{text}</p>}
    </div>
  );
}

/** One story at the desk. What waits is open, with its words in both languages; an earlier one is a row that opens. */
export function DeskStory({
  slug,
  post,
  decides,
  onDesk,
  onRow,
  onStale,
}: {
  slug: string;
  post: NewsDeskPost;
  /** This person looks at the news of others. */
  decides: boolean;
  onDesk: (desk: NewsDesk) => void;
  onRow: (row: NewsDeskPost) => void;
  /** Somebody else has changed it meanwhile. */
  onStale: () => void;
}) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const [opened, setOpened] = React.useState(false);
  const [changing, setChanging] = React.useState(false);
  const [pinning, setPinning] = React.useState(false);

  /** True when the server has it. */
  const act = async (request: ReturnType<typeof decideNews>): Promise<boolean> => {
    setBusy(true);
    setProblem("");
    const res = await orOffline(request);
    setBusy(false);
    if (res.ok && res.data) {
      onDesk(res.data);
      return true;
    }
    const code = String(res.errorBody?.code ?? "");
    setProblem(res.status === 0 ? "offline" : code || "failed");
    if (code === "changed") onStale();
    return false;
  };
  const decide = (decision: NewsDecision) => void act(decideNews(post.id, decision, post.version));
  const may = (decision: NewsDecision) => post.may_decide.includes(decision);
  const pin = (until: NewsPin) => {
    setPinning(false);
    void act(pinNews(post.id, until, post.version));
  };

  const page = `/events/${slug}/news/${post.id}`;
  const { title, small } = headline(post, locale);
  const waits = post.state === "WAITING";
  const open = waits || opened || post.outdated;
  const writer = pickField(locale, post, "author");
  const more = post.photo_count - 1;
  const photo = post.photo === "NONE" ? "" : newsPhotoPath(post.id, true, post.photo_key);
  const about = `${tagOf(post, locale, (kind) => t(`kind.${kind}`))} · ${dayAndTime(locale, post.posted_at ?? post.created_at)}`;
  const from = decides && writer && <p className="text-muted-foreground">{t("from", { name: writer })}</p>;
  const said = (code: string) => t(t.has(`refused.${code}`) ? `refused.${code}` : "refused.failed");

  return (
    <li className="space-y-3 rounded-[14px] border border-border bg-card p-3.5">
      {waits ? (
        <>
          {photo && !changing && (
            <div className="relative">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={photo} alt={t("photoAlt")} loading="lazy" className="max-h-96 min-h-40 w-full rounded-lg bg-secondary object-contain" />
              {more > 0 && <span className="absolute bottom-2 right-2 rounded-lg bg-stone-900/75 px-2.5 py-1 font-bold text-white">+{more}</span>}
            </div>
          )}
          <div>
            <p className="font-semibold text-muted-foreground">{about}</p>
            {from}
          </div>
          {!changing && (
            <>
              <Told post={post} locale={locale} />
              {/* Whoever posts it answers for both languages. */}
              <div className="border-t border-border pt-2">
                <Told post={post} locale={locale === "hi" ? "en" : "hi"} />
              </div>
              {!may("POST") && <p className="font-semibold">{t("state.WAITING")}</p>}
            </>
          )}
        </>
      ) : (
        <button
          type="button"
          aria-expanded={open}
          disabled={post.outdated}
          onClick={() => {
            setOpened(!opened);
            setChanging(false);
          }}
          className="-m-3.5 flex w-[calc(100%+1.75rem)] items-start gap-3 rounded-[14px] p-3.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="min-w-0 flex-1 space-y-0.5">
            <span className="block text-muted-foreground">{about}</span>
            <span className="block break-words font-heading text-[18px] font-bold leading-6">{title}</span>
            <span className="flex flex-wrap items-center gap-x-3 font-semibold">
              {t(`state.${post.state}`)}
              {post.pinned && (
                <span className="inline-flex items-center gap-1.5 text-primary">
                  <Pin className="h-5 w-5 fill-primary" aria-hidden="true" />
                  {t("onTop")}
                </span>
              )}
            </span>
          </span>
          {photo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={photo} alt="" loading="lazy" className="h-20 w-20 shrink-0 rounded-lg bg-secondary object-cover" />
          )}
          {!post.outdated && <ChevronDown className={cn("mt-1 h-5 w-5 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} aria-hidden="true" />}
        </button>
      )}

      {open && (
        <>
          {!waits && !changing && (
            <>
              {from}
              <Told post={post} locale={locale} title={false} />
            </>
          )}
          {!post.ready && <p className={PROBLEM}>{t("notReady")}</p>}
          {post.outdated && (
            <div className={cn(PROBLEM, "space-y-2.5")}>
              <p>{t("outdated")}</p>
              {post.may_change && (
                <div className="grid grid-cols-2 gap-2 text-foreground">
                  <button type="button" disabled={busy} onClick={() => void act(changeNews(post.id, post.version, { result: "WRITE" }))} className={cn(BUTTON, DARK, "px-2 text-base")}>
                    {t("writeAgain")}
                  </button>
                  <button type="button" disabled={busy} onClick={() => void act(changeNews(post.id, post.version, { result: "KEEP" }))} className={HALF}>
                    {t("wordsRight")}
                  </button>
                </div>
              )}
            </div>
          )}
          {problem && (
            <p role="alert" className={PROBLEM}>
              {said(problem)}
            </p>
          )}

          {changing ? (
            <StoryChange post={post} busy={busy} act={act} onRow={onRow} onStale={onStale} onClose={() => setChanging(false)} />
          ) : (
            <>
              {may("POST") && (
                <button
                  type="button"
                  disabled={busy || !post.ready}
                  onClick={() => decide("POST")}
                  className={cn(BUTTON, "min-h-15 w-full bg-primary text-primary-foreground hover:bg-primary-strong")}
                >
                  <Check className="h-5 w-5" strokeWidth={3} aria-hidden="true" />
                  {t("postIt")}
                </button>
              )}
              <div className="grid auto-cols-fr grid-flow-col gap-2 empty:hidden">
                {post.may_change && (
                  <button type="button" disabled={busy} onClick={() => setChanging(true)} className={HALF}>
                    {t("changeStory")}
                  </button>
                )}
                {may("REFUSE") && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      if (window.confirm(t(decides ? "confirmRefuse" : "confirmTakeBack"))) decide("REFUSE");
                    }}
                    className={HALF}
                  >
                    {t(decides ? "doNotPost" : "takeBack")}
                  </button>
                )}
                {may("HIDE") && (
                  <button type="button" disabled={busy} onClick={() => decide("HIDE")} className={HALF}>
                    {t("takeDown")}
                  </button>
                )}
                {may("SHOW") && (
                  <button type="button" disabled={busy} onClick={() => decide("SHOW")} className={HALF}>
                    {t("showAgain")}
                  </button>
                )}
              </div>
              {decides && post.state === "POSTED" && (
                <>
                  <button type="button" disabled={busy} aria-expanded={pinning} onClick={() => setPinning((on) => !on)} className={cn(BUTTON, LINE, "w-full text-base")}>
                    <Pin className="h-5 w-5 shrink-0" aria-hidden="true" />
                    {t("pin.title")}
                  </button>
                  {pinning && (
                    <div role="group" aria-label={t("pin.title")} className="grid gap-2 rounded-xl bg-secondary p-2.5">
                      {[...PINS, ...(post.pinned ? (["OFF"] as const) : [])].map((until) => (
                        <button key={until} type="button" disabled={busy} onClick={() => pin(until)} className={cn(BUTTON, LINE, "min-h-12 text-base")}>
                          {t(`pin.${until}`)}
                        </button>
                      ))}
                      <p className="px-1 text-muted-foreground">{t("pin.hint")}</p>
                    </div>
                  )}
                </>
              )}
              {post.state === "POSTED" && (
                <>
                  <ShareButton look="invite" className="w-full" title={title} text={small} path={page} />
                  <TextLink href={page}>{t("seeIt")}</TextLink>
                </>
              )}
            </>
          )}
        </>
      )}
    </li>
  );
}
