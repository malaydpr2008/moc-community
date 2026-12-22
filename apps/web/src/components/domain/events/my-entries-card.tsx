"use client";

import type { MyEntry } from "@moc-community/api-client";
import { ClipboardList } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { MyInvoiceButton } from "@/components/domain/events/my-invoice-button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
    <Card id="my-entries" className="scroll-mt-20">
      <CardHeader className="flex-row items-center gap-3 space-y-0">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
          <ClipboardList className="h-5 w-5" />
        </div>
        <div className="min-w-0 flex-1">
          <CardTitle className="text-base">{t("myEntriesTitle")}</CardTitle>
          <CardDescription>{t("myEntriesDesc")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {entries.length === 0 && (
          <p className="text-sm text-muted-foreground">
            {t("noEntries")}{" "}
            <Link href="/events" className="font-semibold text-primary underline">
              {t("seeEvents")}
            </Link>
          </p>
        )}
        {/* One invoice for each event, however many games. */}
        {entries
          .filter((e, i) => entries.findIndex((o) => o.festival_slug === e.festival_slug) === i)
          .map((e) => (
            <MyInvoiceButton
              key={e.festival_slug}
              slug={e.festival_slug}
              eventTitle={pickField(locale, e, "festival_title")}
            />
          ))}
        {entries.map((e) => (
          <div key={e.registration_id} className="space-y-2 rounded-lg border border-border bg-background p-3">
            <Link
              href={`/events/${e.festival_slug}/activities/${e.module_slug}`}
              className="block min-h-12 hover:underline"
            >
              <p className="font-semibold text-foreground">
                {e.icon ? `${e.icon} ` : ""}
                {pickField(locale, e, "module_name")} · {pickField(locale, e, "category_name")}
              </p>
              <p className="text-sm text-muted-foreground">
                {pickField(locale, e, "festival_title")}
                {e.start_date ? ` · ${day(e.start_date)}` : ""}
                {e.end_date && e.end_date !== e.start_date ? ` – ${day(e.end_date)}` : ""}
              </p>
              {e.team_name && <p className="text-sm text-muted-foreground">{t("inTeam", { team: e.team_name })}</p>}
            </Link>
            {e.calling_slot_number != null && (
              <div className="space-y-1 rounded-lg border border-indigo-200 bg-indigo-50/70 px-3 py-2 text-base dark:border-indigo-900 dark:bg-indigo-950/40">
                <p className="font-bold text-indigo-900 tabular-nums dark:text-indigo-200">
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
                  <p className="text-sm">{t("askWithdraw")}</p>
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
                  className="min-h-12 rounded-lg border border-rose-300 bg-card px-4 text-sm font-semibold text-rose-700 dark:border-rose-800 dark:text-rose-300"
                >
                  {t("withdraw")}
                </button>
              )
            ) : (
              <p className="text-sm text-muted-foreground">{t("drawMade")}</p>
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
      </CardContent>
    </Card>
  );
}
