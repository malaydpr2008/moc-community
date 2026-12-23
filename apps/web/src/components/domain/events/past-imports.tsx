"use client";

import type { ImportUndone, PastImport } from "@moc-community/api-client";
import { RotateCcw } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { orOffline } from "@/lib/connection";
import { COMMUNITY_TIME_ZONE, formatDate, todayIso } from "@/lib/events/dates";
import { fetchPastImports, undoImport } from "@/lib/events/people-api";
import { pickField } from "@/lib/pick";

const PLAIN_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary disabled:opacity-60";
const RED_BUTTON =
  "inline-flex min-h-12 items-center justify-center rounded-lg bg-rose-700 px-4 text-base font-bold text-white hover:bg-rose-800 disabled:opacity-60";

/** Spec 033 (FR-024): the last sheets, and a way to take a wrong one back. Organizers only. */
export function PastImports({
  slug,
  refreshKey,
  onUndone,
}: {
  slug: string;
  refreshKey?: unknown;
  onUndone?: () => void | Promise<void>;
}) {
  const t = useTranslations("pastImports");
  const locale = useLocale();
  const [rows, setRows] = useState<PastImport[]>([]);
  const [asking, setAsking] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<ImportUndone | null>(null);

  const load = useCallback(async () => {
    const res = await fetchPastImports(slug).catch(() => null);
    if (res?.ok && res.data) setRows(res.data);
  }, [slug]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const undo = async (id: string) => {
    setBusy(true);
    setError(null);
    setDone(null);
    const res = await orOffline(undoImport(slug, id));
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(
        res.errorBody?.code === "lists_locked"
          ? t("error.lists_locked")
          : t(res.status === 403 ? "error.forbidden" : res.status === 0 ? "error.offline" : "error.failed"),
      );
      return;
    }
    setAsking(null);
    setDone(res.data);
    await load();
    await onUndone?.();
  };

  if (rows.length === 0) return null;

  return (
    <section className="space-y-3 rounded-xl border border-border bg-card p-4">
      <div className="space-y-1">
        <h3 className="font-heading text-lg font-bold">{t("title")}</h3>
        <p className="text-base text-muted-foreground">{t("hint")}</p>
      </div>

      {done && (
        <div role="status" className="space-y-2 rounded-lg bg-muted/50 p-3 text-base">
          <p className="font-semibold">
            {t("done", { entries: done.removed, people: done.people_removed })}
            {done.restored > 0 && ` ${t("restored", { count: done.restored })}`}
          </p>
          {done.kept.length > 0 && (
            <>
              <p>{t("kept", { count: done.kept.length })}</p>
              <ul className="max-h-80 space-y-1 overflow-y-auto">
                {done.kept.map((k, i) => (
                  <li key={i} className="break-words">
                    <span className="font-semibold">{k.name}</span> · {pickField(locale, k, "game")} (
                    {pickField(locale, k, "group")}): {t(`reason.${k.reason}`)}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
      {error && (
        <p role="alert" className="text-base font-semibold text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}

      <ul className="space-y-3">
        {rows.map((row) => {
          const left = row.entries + row.team_players + row.people > 0;
          const made = new Date(row.made_at);
          return (
            <li key={row.id} className="space-y-2 rounded-lg border border-border p-3 text-base">
              <p className="break-words font-semibold">{row.file_name || t("noName")}</p>
              <p className="text-muted-foreground">
                {formatDate(locale, todayIso(made))},{" "}
                {made.toLocaleTimeString(locale === "hi" ? "hi-IN" : "en-IN", {
                  hour: "numeric",
                  minute: "2-digit",
                  timeZone: COMMUNITY_TIME_ZONE,
                })}
                {row.made_by && ` · ${row.made_by}`}
              </p>
              <p>
                {row.undone_at
                  ? left
                    ? t("undoneLeft", { entries: row.entries + row.team_players })
                    : t("undone")
                  : t("added", { entries: row.entries, people: row.people })}
                {!row.undone_at && row.team_players > 0 && ` ${t("addedPlayers", { count: row.team_players })}`}
              </p>
              {left &&
                (asking === row.id ? (
                  <div role="alert" className="space-y-3 rounded-lg bg-muted/50 p-3">
                    <p className="font-semibold">{t("ask")}</p>
                    <p>{t("askMore")}</p>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" disabled={busy} onClick={() => void undo(row.id)} className={RED_BUTTON}>
                        {t(busy ? "undoing" : "yes")}
                      </button>
                      <button type="button" disabled={busy} onClick={() => setAsking(null)} className={PLAIN_BUTTON}>
                        {t("cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setAsking(row.id)}
                    className={PLAIN_BUTTON}
                  >
                    <RotateCcw className="h-5 w-5" aria-hidden="true" />
                    {t(row.undone_at ? "again" : "undo")}
                  </button>
                ))}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
