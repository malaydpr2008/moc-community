"use client";

import type { MyEntry } from "@moc-community/api-client";
import { ClipboardList } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Link } from "@/i18n/routing";
import { createCategoryRegistration, fetchMyEntries, updateRegistration } from "@/lib/events/api";
import { pickField } from "@/lib/pick";

/** Spec 011 Part B: the groups I am entered in, with withdraw before the draw. */
export function MyEntriesCard() {
  const t = useTranslations("join");
  const locale = useLocale();
  const [entries, setEntries] = useState<MyEntry[] | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [undo, setUndo] = useState<MyEntry | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await fetchMyEntries();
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
    const res = await updateRegistration(entry.registration_id, { status: "WITHDRAWN" });
    setAsking(null);
    if (!res.ok) {
      setError(t.has(`error.${res.error}`) ? t(`error.${res.error}`) : t("error.failed"));
      return;
    }
    setUndo(entry.team_name ? null : entry);
    await load();
  };

  const joinAgain = async (entry: MyEntry) => {
    setUndo(null);
    const res = await createCategoryRegistration(entry.category_id, {});
    if (!res.ok) setError(t.has(`error.${res.error}`) ? t(`error.${res.error}`) : t("error.failed"));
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
          <p className="flex flex-wrap items-center gap-3 text-sm font-medium text-emerald-700 dark:text-emerald-300">
            {t("withdrawn")}
            <button
              type="button"
              onClick={() => joinAgain(undo)}
              className="min-h-11 rounded-lg px-3 font-semibold text-primary underline"
            >
              {t("undo")}
            </button>
          </p>
        )}
        {error && <p className="text-sm font-medium text-rose-700 dark:text-rose-300">{error}</p>}
      </CardContent>
    </Card>
  );
}
