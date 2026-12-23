"use client";

import type { MyEntry } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { createCategoryRegistration, fetchMyEntries, updateRegistration } from "@/lib/events/api";
import { needsJoinForm } from "@/lib/events/intake";
import { pick, pickField } from "@/lib/pick";

/** Spec 011 Part B: the groups I am entered in, with withdraw before the draw. */
export function MyEntriesCard() {
  const t = useTranslations("join");
  const tQueue = useTranslations("callingQueue");
  const locale = useLocale();
  const [entries, setEntries] = useState<MyEntry[] | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [undo, setUndo] = useState<MyEntry | null>(null);
  const [error, setError] = useState<string | null>(null);
  /** Undo needs answers this card does not ask for: point to the activity's page instead. */
  const [askThere, setAskThere] = useState<MyEntry | null>(null);

  const load = useCallback(async () => {
    const res = await orOffline(fetchMyEntries());
    if (res.ok && res.data) setEntries(res.data);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const day = (iso: string | null | undefined) =>
    iso
      ? new Date(`${iso}T00:00:00`).toLocaleDateString(locale === "hi" ? "hi-IN" : "en-IN", {
          day: "numeric",
          month: "long",
          year: "numeric",
        })
      : "";

  const withdraw = async (entry: MyEntry) => {
    setError(null);
    setAskThere(null);
    const res = await orOffline(
      updateRegistration(entry.registration_id, { status: "WITHDRAWN" }),
    );
    setAsking(null);
    if (!res.ok) {
      setError(t.has(`error.${res.error}`) ? t(`error.${res.error}`) : t("error.failed"));
      return;
    }
    setUndo(entry.team_name ? null : entry);
    await load();
  };

  const joinAgain = async (entry: MyEntry) => {
    setError(null);
    const res = await orOffline(createCategoryRegistration(entry.category_id, {}));
    if (res.error !== "offline") setUndo(null);
    if (!res.ok) {
      if (needsJoinForm(res.error)) setAskThere(entry);
      else setError(t.has(`error.${res.error}`) ? t(`error.${res.error}`) : t("error.failed"));
    }
    await load();
  };

  if (entries === null) return null;

  return (
    <section id="my-entries" className="scroll-mt-20 space-y-3 border-t border-border pt-6">
      <h2 className={SECTION_TITLE}>{t("myEntriesTitle")}</h2>
      <p className="text-muted-foreground">{t("myEntriesDesc")}</p>
      <div className="space-y-3">
        {entries.length === 0 && (
          <p className="text-base text-muted-foreground">
            {t("noEntries")}{" "}
            <Link href="/events" className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4">
              {t("seeEvents")}
            </Link>
          </p>
        )}
        {entries.map((e) => (
          <div key={e.registration_id} className="space-y-2 border-t border-border py-3">
            <Link
              href={`/events/${e.festival_slug}/activities/${e.module_slug}`}
              className="block min-h-12 hover:underline"
            >
              <p className="font-semibold text-foreground">
                {e.icon ? `${e.icon} ` : ""}
                {pickField(locale, e, "module_name")}, {pickField(locale, e, "category_name")}
              </p>
              <p className="text-base text-muted-foreground">
                {pickField(locale, e, "festival_title")}
                {e.start_date ? ` · ${day(e.start_date)}` : ""}
                {e.end_date && e.end_date !== e.start_date ? ` – ${day(e.end_date)}` : ""}
              </p>
              {e.team_name && <p className="text-base text-muted-foreground">{t("inTeam", { team: e.team_name })}</p>}
            </Link>
            {e.calling_slot_number != null && (
              <div className="space-y-1 rounded-lg bg-accent px-3 py-2 text-base">
                <p className="font-bold tabular-nums">
                  {e.calling_now_on_stage_slot != null
                    ? tQueue("confirmedSlotProgress", {
                        current: e.calling_now_on_stage_slot,
                        yours: e.calling_slot_number,
                      })
                    : tQueue("confirmedSlotOnly", {
                        yours: e.calling_slot_number,
                      })}
                </p>
                {(e.calling_session_starts_at ||
                  pick(locale, e.calling_stage_label, e.calling_stage_label_hi)) && (
                  <p className="text-base text-muted-foreground">
                    {e.calling_session_starts_at
                      ? tQueue("sessionStartsDisplay", {
                          time: new Intl.DateTimeFormat(
                            locale === "hi" ? "hi-IN" : "en-IN",
                            {
                              day: "numeric",
                              month: "short",
                              hour: "numeric",
                              minute: "2-digit",
                              timeZone: "Asia/Kolkata",
                            },
                          ).format(new Date(e.calling_session_starts_at)),
                        })
                      : null}
                    {e.calling_session_starts_at &&
                    pick(locale, e.calling_stage_label, e.calling_stage_label_hi)
                      ? " · "
                      : null}
                    {pick(locale, e.calling_stage_label, e.calling_stage_label_hi)
                      ? tQueue("stageDisplay", {
                          stage: pick(locale, e.calling_stage_label, e.calling_stage_label_hi),
                        })
                      : null}
                  </p>
                )}
              </div>
            )}
            {e.can_withdraw ? (
              asking === e.registration_id ? (
                <div className="space-y-2">
                  <p className="text-base">{t("askWithdraw")}</p>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => withdraw(e)}
                      className="min-h-12 rounded-lg bg-rose-600 px-3 font-semibold text-white"
                    >
                      {t("yesWithdraw")}
                    </button>
                    <button
                      type="button"
                      onClick={() => setAsking(null)}
                      className="min-h-12 rounded-lg border border-border bg-card px-3 font-semibold"
                    >
                      {t("no")}
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setAsking(e.registration_id)}
                  className="min-h-12 rounded-lg border border-input px-4 text-base font-semibold text-destructive"
                >
                  {t("withdraw")}
                </button>
              )
            ) : (
              <p className="text-base text-muted-foreground">
                {e.lists_locked ? (
                  <>
                    {t("listsLocked")}{" "}
                    <Link
                      href={`/events/${e.festival_slug}/participants`}
                      className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4"
                    >
                      {t("askForChange")}
                    </Link>
                  </>
                ) : (
                  t("drawMade")
                )}
              </p>
            )}
          </div>
        ))}
        {undo && (
          <p className="flex flex-wrap items-center gap-3 text-base font-medium text-emerald-700 dark:text-emerald-300">
            {t("withdrawn")}
            <button
              type="button"
              onClick={() => joinAgain(undo)}
              className="min-h-12 rounded-lg px-3 font-semibold text-primary underline"
            >
              {t("undo")}
            </button>
          </p>
        )}
        {askThere && (
          <div role="alert" className="space-y-3 rounded-lg border border-border bg-background p-3">
            <p className="text-base text-foreground">
              {t("undoNeedsForm", { group: pickField(locale, askThere, "category_name") })}
            </p>
            <Link
              href={`/events/${askThere.festival_slug}/activities/${askThere.module_slug}`}
              className="flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-4 py-2 text-center text-base font-semibold text-primary-foreground sm:w-auto"
            >
              {t("openActivity", { activity: pickField(locale, askThere, "module_name") })}
            </Link>
          </div>
        )}
        {error && (
          <p role="alert" className="text-base font-medium text-rose-700 dark:text-rose-300">
            {error}
          </p>
        )}
      </div>
    </section>
  );
}
