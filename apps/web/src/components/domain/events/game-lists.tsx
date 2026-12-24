"use client";

import type { EventCategory } from "@moc-community/api-client";
import { AlertTriangle, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { orOffline } from "@/lib/connection";
import { deleteCategory } from "@/lib/events/api";
import { doubledLists } from "@/lib/game-lists";
import { localDb } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const BUTTON = "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg px-4 text-base font-semibold disabled:opacity-50";

/** Spec 066: every list of the game, however it was made. Empty ones can be ticked and removed. */
export function GameLists({ lists, onChanged }: { lists: readonly EventCategory[]; onChanged: () => void | Promise<void> }) {
  const t = useTranslations("listBuilder");
  const locale = useLocale();
  const [picked, setPicked] = React.useState<ReadonlySet<string>>(new Set());
  const [asking, setAsking] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const nameOf = (list: EventCategory) => pickField(locale, list, "name");
  const chosen = lists.filter((l) => picked.has(l.id) && !l.registrations_count);
  const doubled = doubledLists(lists);

  const toggle = (id: string) => {
    setAsking(false);
    setError(null);
    setNotice(null);
    setPicked((old) => {
      const next = new Set(old);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  };

  const remove = async () => {
    setBusy(true);
    setError(null);
    let removed = 0;
    let problem: string | null = null;
    for (const list of chosen) {
      const res = await orOffline(deleteCategory(list.id));
      if (res.ok || res.status === 404) {
        removed += 1;
        await localDb.categories.delete(list.id).catch(() => {});
        continue;
      }
      const code = typeof res.errorBody?.code === "string" ? res.errorBody.code : "";
      const text = code && t.has(`removeError.${code}`) ? t(`removeError.${code}`) : t("removeError.generic");
      problem ??= `${nameOf(list)}: ${text}`;
    }
    setBusy(false);
    setAsking(false);
    setPicked(new Set());
    setError(problem);
    setNotice(removed > 0 ? t("removedNote", { removed }) : null);
    await onChanged();
  };

  if (lists.length === 0 && !notice) return null;
  return (
    <section className="space-y-3 rounded-2xl border border-border bg-card p-4 sm:p-5">
      <div>
        <h3 className="font-heading text-lg font-bold">{t("allTitle", { count: lists.length })}</h3>
        <p className="mt-1 text-base text-muted-foreground">{t("allHint")}</p>
      </div>
      {doubled.length > 0 && (
        <p className="flex gap-2 rounded-lg bg-amber-50 p-3 text-base text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
          <AlertTriangle aria-hidden className="mt-0.5 h-5 w-5 shrink-0" />
          <span>{t("doubled", { names: doubled.map(nameOf).join(", ") })}</span>
        </p>
      )}
      <ul className="divide-y divide-border border-y border-border">
        {lists.map((list) => {
          const count = list.registrations_count ?? 0;
          return (
            <li key={list.id}>
              <label className={cn("flex min-h-14 items-center gap-3 py-2 text-base", count === 0 && "cursor-pointer")}>
                {count === 0 ? (
                  <input
                    type="checkbox"
                    className="h-6 w-6 shrink-0"
                    checked={picked.has(list.id)}
                    disabled={busy}
                    onChange={() => toggle(list.id)}
                  />
                ) : (
                  <span aria-hidden className="h-6 w-6 shrink-0" />
                )}
                <span className="min-w-0 flex-1">
                  <span className="block break-words font-semibold">{nameOf(list)}</span>
                  <span className="block text-muted-foreground">
                    {t("listEntries", { count })}
                    {list.registration_open === false && ` · ${t("listHidden")}`}
                  </span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      )}
      {chosen.length > 0 && !asking && (
        <button type="button" className={cn(BUTTON, "w-full border border-destructive text-destructive sm:w-auto")} onClick={() => setAsking(true)}>
          <Trash2 aria-hidden className="h-5 w-5" />
          {t("removeButton", { count: chosen.length })}
        </button>
      )}
      {chosen.length > 0 && asking && (
        <div role="alert" className="space-y-3 rounded-lg border border-destructive p-3">
          <p className="text-base font-semibold">{t("confirmRemoveTitle", { count: chosen.length })}</p>
          <p className="text-base">{chosen.map(nameOf).join(", ")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} className={cn(BUTTON, "bg-destructive text-white")} onClick={() => void remove()}>
              {t("removeButton", { count: chosen.length })}
            </button>
            <button type="button" disabled={busy} className={cn(BUTTON, "border border-border")} onClick={() => setAsking(false)}>
              {t("cancel")}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
