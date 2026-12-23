"use client";

import { Lock, LockOpen } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { orOffline } from "@/lib/connection";
import { updateFestivalSettings } from "@/lib/events/ops-api";

type Fest = { slug?: string; lists_locked?: boolean };

/** ADR 0017: true when this person may only send requests, because the final lists are in. */
export function useListsFrozen(festival: Fest | null | undefined): boolean {
  const { session } = useAuth();
  return Boolean(festival?.lists_locked) && !session.is_global_admin;
}

/** Over every tab of the event manager while the lists are locked. */
export function FinalListsNote({ festival }: { festival: Fest }) {
  const t = useTranslations("finalLists");
  const frozen = useListsFrozen(festival);
  if (!festival.lists_locked) return null;
  return (
    <p className="flex items-start gap-3 rounded-xl border border-border bg-secondary px-4 py-3 text-base print:hidden">
      <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <span>
        <strong className="block font-bold">{t("lockedTitle")}</strong>
        {t(frozen ? "lockedStaff" : "lockedAdmin")}
      </span>
    </p>
  );
}

/** For site admins: lock the lists after the import, or open them again. */
export function FinalListsSwitch({
  festival,
  onChanged,
}: {
  festival: Fest;
  onChanged: (message: string | null, error?: string | null) => void | Promise<void>;
}) {
  const t = useTranslations("finalLists");
  const { session } = useAuth();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const locked = Boolean(festival.lists_locked);
  if (!session.is_global_admin || !festival.slug) return null;
  const slug = festival.slug;

  const save = async () => {
    setBusy(true);
    const res = await orOffline(updateFestivalSettings(slug, { lists_locked: !locked }));
    setBusy(false);
    setAsking(false);
    if (res.ok) await onChanged(t(locked ? "opened" : "locked"));
    else await onChanged(null, t(res.error === "offline" ? "offline" : "failed"));
  };

  const button =
    "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg px-4 text-base font-bold disabled:opacity-60";
  return (
    <section className="space-y-3 rounded-lg border border-border p-4">
      <h3 className="font-heading text-base font-bold">{t("title")}</h3>
      <p className="text-base text-muted-foreground">{t(locked ? "openHint" : "lockHint")}</p>
      {asking ? (
        <div className="space-y-3">
          <p className="text-base font-semibold">{t(locked ? "askOpen" : "askLock")}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void save()}
              className={`${button} bg-foreground text-background`}
            >
              {t(locked ? "yesOpen" : "yesLock")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setAsking(false)}
              className={`${button} border border-border bg-background`}
            >
              {t("no")}
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setAsking(true)}
          className={
            locked
              ? `${button} w-full border border-border bg-background sm:w-auto`
              : `${button} w-full bg-foreground text-background sm:w-auto`
          }
        >
          {locked ? (
            <LockOpen className="h-5 w-5" aria-hidden="true" />
          ) : (
            <Lock className="h-5 w-5" aria-hidden="true" />
          )}
          {t(locked ? "open" : "lock")}
        </button>
      )}
    </section>
  );
}
