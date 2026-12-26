"use client";

import { Check, LoaderCircle } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { SOFT, Tag } from "@/components/domain/control/bits";
import { NotHere } from "@/components/domain/fresh";
import { BUTTON, DONE, LINE, PROBLEM, useSignedIn } from "@/components/domain/news/bits";
import { CARD_TITLE, PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { Link, useRouter } from "@/i18n/routing";
import { plainError } from "@/lib/connection";
import { dayInWords } from "@/lib/event-desk";
import { CHOICES, outlookOf, type CoverageChoice } from "@/lib/events/coverage-choice";
import { fetchFrontPage, renewPages, saveChoice, type FrontPage } from "@/lib/events/front-page-api";
import { cn } from "@/lib/utils";

/** What visitors see now, and the three choices. One tap saves. */
function WhenToShow() {
  const t = useTranslations("frontPage");
  const locale = useLocale();
  const router = useRouter();
  const [page, setPage] = React.useState<FrontPage | null>(null);
  const [failed, setFailed] = React.useState(false);
  const [saving, setSaving] = React.useState<CoverageChoice | null>(null);
  const [note, setNote] = React.useState<{ ok: boolean; text: string } | null>(null);
  const busy = React.useRef(false);

  const load = React.useCallback(async () => {
    const now = await fetchFrontPage();
    if (now) setPage(now);
    setFailed(!now);
    return now;
  }, []);

  React.useEffect(() => {
    // Somebody may come back to this page after days, or another admin has changed it.
    const again = () => {
      if (document.visibilityState !== "visible") return;
      setNote((old) => (old?.ok ? null : old));
      void load();
    };
    again();
    document.addEventListener("visibilitychange", again);
    window.addEventListener("online", again);
    return () => {
      document.removeEventListener("visibilitychange", again);
      window.removeEventListener("online", again);
    };
  }, [load]);

  if (!page) return <NotHere state={failed ? "failed" : "loading"} gone="" again={() => void load()} />;

  const choose = async (choice: CoverageChoice) => {
    if (busy.current || choice === page.choice) return;
    busy.current = true;
    setSaving(choice);
    setNote(null);
    const res = await saveChoice(choice);
    // Without an answer it can be saved all the same, so the server is asked.
    const now = await load();
    const saved = res.ok || now?.choice === choice;
    if (saved && !now) setPage({ ...page, choice });
    const renewed = saved && (await renewPages()).ok;
    if (saved) router.refresh();
    setNote(
      saved
        ? { ok: true, text: t(renewed ? "saved" : "savedSoon") }
        : { ok: false, text: [t("notSaved"), plainError(res)].filter(Boolean).join(" ") },
    );
    setSaving(null);
    busy.current = false;
  };

  const { sees, next, day } = outlookOf(page.choice, page.event);
  return (
    <>
      <section className={cn(SOFT, "space-y-0.5")}>
        <p>{t("now")}</p>
        <p className={CARD_TITLE}>{t(`sees.${sees}`)}</p>
        <p>{t(`next.${next}`, { day: day && dayInWords(locale, day) })}</p>
      </section>

      <div role="group" aria-label={t("when")} className="space-y-2.5">
        {CHOICES.map((choice) => {
          const chosen = choice === page.choice;
          return (
            <button
              key={choice}
              type="button"
              aria-pressed={chosen}
              aria-busy={choice === saving}
              onClick={() => void choose(choice)}
              className={cn(
                "flex w-full items-start gap-3 rounded-[14px] border p-3.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
                chosen ? "border-primary bg-accent" : LINE,
              )}
            >
              <span
                aria-hidden="true"
                className={cn(
                  "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2",
                  chosen ? "border-primary bg-primary text-primary-foreground" : "border-stone-400 dark:border-stone-500",
                )}
              >
                {choice === saving ? <LoaderCircle className="h-4 w-4 animate-spin" /> : chosen && <Check className="h-4 w-4" />}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                  <span className="text-[17px] font-bold leading-7">{t(`choice.${choice}`)}</span>
                  {choice === "auto" && <Tag>{t("advice")}</Tag>}
                </span>
                <span className="block">{t(`about.${choice}`)}</span>
              </span>
            </button>
          );
        })}
      </div>

      {note && (
        <p role={note.ok ? "status" : "alert"} className={note.ok ? DONE : PROBLEM}>
          {note.text}
        </p>
      )}
      <Link href="/" className={cn(BUTTON, LINE, "w-full")}>
        {t("open")}
      </Link>
      <p className="text-muted-foreground">{t("links")}</p>
    </>
  );
}

/** Spec 075: a site admin decides when visitors see the coverage. */
export default function FrontPageSettings() {
  const t = useTranslations("frontPage");
  const { session, isLoading } = useAuth();
  const ready = useSignedIn("/work/settings/front-page");
  if (isLoading || !ready) return null;
  if (!session.is_global_admin) return <p>{t("adminsOnly")}</p>;
  return (
    <div className="mx-auto max-w-2xl space-y-5 pb-10 text-base">
      <TextLink href="/work">{t("back")}</TextLink>
      <div className="space-y-1.5">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="text-muted-foreground">{t("intro")}</p>
      </div>
      <WhenToShow />
    </div>
  );
}
