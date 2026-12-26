"use client";

import type { ImportUndone, PastImport } from "@moc-community/api-client";
import { RotateCcw } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { COMMUNITY_TIME_ZONE, formatDate, todayIso } from "@/lib/events/dates";
import { fetchPastImports, undoImport } from "@/lib/events/people-api";
import { pickField } from "@/lib/pick";

const PLAIN_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary disabled:opacity-60";
const RED_BUTTON =
  "inline-flex min-h-12 items-center justify-center rounded-lg bg-rose-700 px-4 text-base font-bold text-white hover:bg-rose-800 disabled:opacity-60";

/** So many games of a file are named. */
const GAMES_SAID = 3;

/** What is still there of a file. Nothing: there is nothing to take back any more. */
const stillThere = (row: PastImport): boolean =>
  row.entries + row.team_players + row.people + row.games + row.groups + row.changed > 0;

/** Spec 033 (FR-024): the last files, and a way to take a wrong one back. Site admins only. */
export function PastImports({
  slug,
  refreshKey,
  onUndone,
  empty,
}: {
  slug: string;
  refreshKey?: unknown;
  onUndone?: () => void | Promise<void>;
  /** What to say when nothing was brought in yet. */
  empty: string;
}) {
  const t = useTranslations("pastImports");
  const locale = useLocale();
  const [rows, setRows] = useState<PastImport[] | null>(null);
  const [away, setAway] = useState(false);
  const [asking, setAsking] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<ImportUndone | null>(null);

  const load = useCallback(async () => {
    const res = await fetchPastImports(slug).catch(() => null);
    setAway(!res?.ok);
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
      const code = res.errorBody?.code;
      setError(
        code === "lists_locked" || code === "later_first"
          ? t(`error.${code}`)
          : t(res.status === 403 ? "error.forbidden" : res.status === 0 ? "error.offline" : "error.failed"),
      );
      // Somebody else may have brought in a file since the list was read.
      if (code === "later_first") await load();
      return;
    }
    setAsking(null);
    setDone(res.data);
    await load();
    await onUndone?.();
  };

  const madeAt = (row: PastImport): string => {
    const made = new Date(row.made_at);
    const time = made.toLocaleTimeString(locale === "hi" ? "hi-IN" : "en-IN", {
      hour: "numeric",
      minute: "2-digit",
      timeZone: COMMUNITY_TIME_ZONE,
    });
    return `${formatDate(locale, todayIso(made))}, ${time}`;
  };

  const whatItDid = (row: PastImport): string =>
    [
      row.entries + row.people > 0 && t("added", { entries: row.entries, people: row.people }),
      row.team_players > 0 && t("addedPlayers", { count: row.team_players }),
      row.games + row.groups > 0 && t("addedGames", { games: row.games, groups: row.groups }),
      row.changed > 0 && t("changed", { count: row.changed }),
    ]
      .filter(Boolean)
      .join(" ");

  const games = ({ about }: PastImport): string =>
    [
      about
        .slice(0, GAMES_SAID)
        .map((game) => pickField(locale, game, "name"))
        .join(", "),
      about.length > GAMES_SAID && t("more", { count: about.length - GAMES_SAID }),
    ]
      .filter(Boolean)
      .join(" ");

  if (!rows) return away ? <p role="alert">{t("error.load")}</p> : <LoadingBox className="h-40 rounded-xl bg-secondary" />;
  if (rows.length === 0) return <p>{empty}</p>;

  return (
    <section className="space-y-3">
      <p>{t("hint")}</p>

      {done && (
        <div role="status" className="space-y-2 rounded-lg bg-muted/50 p-3 text-base">
          <p className="font-semibold">
            {[
              done.removed + done.people_removed > 0 && t("done", { entries: done.removed, people: done.people_removed }),
              done.games + done.groups > 0 && t("undoneGames", { games: done.games, groups: done.groups }),
              done.put_back > 0 && t("putBack", { count: done.put_back }),
              done.restored > 0 && t("restored", { count: done.restored }),
            ]
              .filter(Boolean)
              .join(" ") || t("nothing")}
          </p>
          {done.kept.length > 0 && (
            <>
              <p>{t("kept", { count: done.kept.length })}</p>
              <ul className="max-h-80 space-y-1 overflow-y-auto">
                {done.kept.map((k, i) => (
                  <li key={i} className="break-words">
                    <span className="font-semibold">{k.name}</span>
                    {[pickField(locale, k, "game"), pickField(locale, k, "group")]
                      .filter((where) => where && where !== k.name)
                      .map((where) => ` · ${where}`)}
                    : {t(`reason.${k.reason}`)}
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
          const left = stillThere(row);
          // Files that build on each other go back from the newest to the oldest.
          const later = rows.find((r) => r.id === row.waits_for);
          return (
            <li key={row.id} className="space-y-2 rounded-lg border border-border p-3 text-base">
              <p className="break-words font-semibold">{row.file_name || t("noName")}</p>
              {row.about.length > 0 && <p className="break-words">{games(row)}</p>}
              <p className="text-muted-foreground">
                {madeAt(row)}
                {row.made_by && ` · ${row.made_by}`}
              </p>
              <p>{row.undone_at ? t(left ? "undoneLeft" : "undone") : whatItDid(row)}</p>
              {left && later && <p>{t("waitsFor", { name: later.file_name || t("noName"), when: madeAt(later) })}</p>}
              {left &&
                !later &&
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
