"use client";

import type { JoinCheck } from "@moc-community/api-client";
import { CheckCircle2, Info, UserPlus } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { createCategoryRegistration, fetchJoinCheck, updateRegistration } from "@/lib/events/api";
import { hasPassed } from "@/lib/events/intake";
import { divisionRule } from "@/lib/library";
import { pickField } from "@/lib/pick";

type Group = {
  id: string;
  entry_type: string;
  division?: {
    name: string;
    name_hi: string;
    age_min: number | null;
    age_max: number | null;
    gender: string;
  } | null;
};

/** Spec 011 Part B: Join with yes / no and the reason, and withdraw before the draw. */
export function JoinPanel({
  group,
  needsForm,
  onJoinForm,
  onChanged,
  refreshKey,
}: {
  group: Group;
  needsForm: boolean;
  /** Pairs, teams, a performance title and an activity's questions or rules need the form. */
  onJoinForm: () => void;
  onChanged: () => void | Promise<void>;
  refreshKey: number;
}) {
  const t = useTranslations("join");
  const tLib = useTranslations("library");
  const locale = useLocale();
  const slug = String(useParams<{ slug: string }>()?.slug ?? "");
  const [check, setCheck] = useState<JoinCheck | null>(null);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [undoable, setUndoable] = useState(false);

  const load = useCallback(async () => {
    const res = await orOffline(fetchJoinCheck(group.id));
    if (res.error === "offline") return; // Keep what is on the screen.
    setCheck(res.ok && res.data ? res.data : null);
  }, [group.id]);

  useEffect(() => {
    setNote(null);
    setError(null);
    setAsking(false);
    setUndoable(false);
    void load();
  }, [load, refreshKey]);

  if (!check) return null;

  const when = (iso: string | null | undefined) =>
    iso
      ? new Date(iso).toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
          day: "numeric",
          month: "long",
          hour: "numeric",
          minute: "2-digit",
        })
      : "";

  const d = group.division;
  const rule = d ? divisionRule({ ...d, gender: (d.gender || "") as "" | "MALE" | "FEMALE" }) : null;
  const ruleText =
    d && rule
      ? `${pickField(locale, d, "name")}: ${tLib(`ageRule.${rule.age}`, {
          min: rule.min ?? 0,
          max: rule.max ?? 0,
        })} · ${tLib(`genderOpt.${rule.gender || "ANY"}`)}`
      : null;

  const joinNow = async () => {
    if (needsForm) {
      onJoinForm();
      return;
    }
    setBusy(true);
    setError(null);
    const res = await orOffline(createCategoryRegistration(group.id, {}));
    setBusy(false);
    if (!res.ok) {
      setError(t.has(`error.${res.error}`) ? t(`error.${res.error}`) : t("error.failed"));
      return;
    }
    setNote(t("joined"));
    await load();
    await onChanged();
  };

  const withdraw = async () => {
    if (!check.registration_id) return;
    setBusy(true);
    setError(null);
    const res = await orOffline(
      updateRegistration(check.registration_id, { status: "WITHDRAWN" }),
    );
    setBusy(false);
    setAsking(false);
    if (!res.ok) {
      setError(t.has(`error.${res.error}`) ? t(`error.${res.error}`) : t("error.failed"));
      return;
    }
    setNote(t("withdrawn"));
    setUndoable(!needsForm);
    await load();
    await onChanged();
  };

  const undo = async () => {
    setUndoable(false);
    await joinNow();
  };

  const box = "rounded-lg border px-4 py-3 text-base";
  const quiet = `${box} border-border bg-muted/40 text-muted-foreground`;

  return (
    <div className="space-y-2">
      {ruleText && <p className="text-base text-muted-foreground">{t("whoFits", { rule: ruleText })}</p>}

      {check.state === "open" && (
        <div className="space-y-2">
          <button
            type="button"
            disabled={busy}
            onClick={joinNow}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground hover:opacity-95 disabled:opacity-60"
          >
            <UserPlus className="h-5 w-5" />
            {t("join")}
          </button>
          {check.unknown.length > 0 && (
            <p className="flex items-start gap-2 text-base text-muted-foreground">
              <Info className="mt-1 h-4 w-4 shrink-0" />
              <span>
                {t("unknownNote", { what: check.unknown.map((u) => t(`detail.${u}`)).join(", ") })}{" "}
                <Link href="/me" className="inline-flex min-h-12 items-center font-semibold text-primary underline">
                  {t("fillProfile")}
                </Link>
              </span>
            </p>
          )}
        </div>
      )}

      {check.state === "joined" && (
        <div className={`${box} space-y-3 border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200`}>
          <p className="flex items-center gap-2 font-semibold">
            <CheckCircle2 className="h-5 w-5" />
            {t("youAreIn")}
          </p>
          {check.can_withdraw ? (
            asking ? (
              <div className="space-y-2">
                <p>{t("askWithdraw")}</p>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={withdraw}
                    className="min-h-12 rounded-lg bg-rose-600 px-3 font-semibold text-white disabled:opacity-60"
                  >
                    {t("yesWithdraw")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setAsking(false)}
                    className="min-h-12 rounded-lg border border-border bg-card px-3 font-semibold text-foreground"
                  >
                    {t("no")}
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAsking(true)}
                className="min-h-12 rounded-lg border border-rose-300 bg-card px-4 font-semibold text-rose-700 dark:border-rose-800 dark:text-rose-300"
              >
                {t("withdraw")}
              </button>
            )
          ) : (
            <p>
              {check.lists_locked ? (
                <>
                  {t("listsLocked")}{" "}
                  <Link
                    href={`/events/${slug}/participants`}
                    className="inline-flex min-h-12 items-center font-semibold underline underline-offset-4"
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
      )}

      {check.state === "not_fit" && (
        <p className={`${box} border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200`}>
          {t("notFit", { why: check.problems.map((p) => t(`why.${p}`)).join(" ") })}
        </p>
      )}
      {check.state === "sign_in" && (
        <Link
          href="/auth/login"
          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-5 font-semibold text-primary"
        >
          <UserPlus className="h-5 w-5" />
          {t("signIn")}
        </Link>
      )}
      {check.state === "staff_only" && <p className={quiet}>{t("staffOnly")}</p>}
      {check.state === "not_yet" && <p className={quiet}>{t("notYet", { when: when(check.opens_at) })}</p>}
      {check.state === "closed" && (
        <p className={quiet}>
          {check.lists_locked ? (
            <>
              {t("listsLockedClosed")}{" "}
              <Link
                href={`/events/${slug}/digitize`}
                className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4"
              >
                {t("sendRequest")}
              </Link>
            </>
          ) : hasPassed(check.closes_at) ? t("closedOn", { when: when(check.closes_at) }) : t("closed")}
        </p>
      )}
      {check.state === "full" && <p className={quiet}>{t("full")}</p>}
      {check.state === "open" && check.closes_at && (
        <p className="text-base text-muted-foreground">{t("closesAt", { when: when(check.closes_at) })}</p>
      )}

      {note && (
        <p className="flex flex-wrap items-center gap-3 text-base font-medium text-emerald-700 dark:text-emerald-300">
          {note}
          {undoable && (
            <button type="button" onClick={undo} className="min-h-12 rounded-lg px-3 font-semibold text-primary underline">
              {t("undo")}
            </button>
          )}
        </p>
      )}
      {error && <p role="alert" className="text-base font-medium text-rose-700 dark:text-rose-300">{error}</p>}
    </div>
  );
}
