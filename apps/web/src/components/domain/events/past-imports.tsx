"use client";

import type { ImportUndone, PastImport } from "@moc-community/api-client";
import { RotateCcw, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useSync } from "@/components/domain/sync-provider";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { lessThanCame, notSure, stillThere } from "@/lib/events/clean-up";
import { COMMUNITY_TIME_ZONE, formatDate, todayIso } from "@/lib/events/dates";
import { fetchPastImports, undoImport } from "@/lib/events/people-api";
import { pickField } from "@/lib/pick";

const PLAIN_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary disabled:opacity-60";
const RED_BUTTON =
  "inline-flex min-h-12 items-center justify-center rounded-lg bg-rose-700 px-4 text-base font-bold text-white hover:bg-rose-800 disabled:opacity-60";

/** So many games of a file are named. */
const GAMES_SAID = 3;
/** So many files at once; the rest opens with one tap. */
const FIRST = 10;

/** Spec 033 (FR-024): the files so far, and a way to take a wrong one back. Site admins only. */
export function PastImports({
  slug,
  refreshKey,
  onUndone,
  empty,
  removeHref,
}: {
  slug: string;
  refreshKey?: unknown;
  onUndone?: () => void | Promise<void>;
  /** What to say when nothing was brought in yet. */
  empty: string;
  /** Where all names go at once: the way out when a file cannot be taken back. */
  removeHref: string;
}) {
  const t = useTranslations("pastImports");
  const locale = useLocale();
  const { isOnline } = useSync();
  const [rows, setRows] = useState<PastImport[] | null>(null);
  const [away, setAway] = useState(false);
  const [all, setAll] = useState(false);
  const [asking, setAsking] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<ImportUndone | null>(null);
  const answer = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    const res = await fetchPastImports(slug).catch(() => null);
    setAway(!res?.ok);
    if (res?.ok && res.data) setRows(res.data);
  }, [slug]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  // The button of an older file is far below the place where the answer stands.
  useEffect(() => {
    if (done || error) answer.current?.scrollIntoView({ block: "center" });
  }, [done, error]);

  const undo = async (id: string) => {
    setError(null);
    setDone(null);
    if (!isOnline) return setError(t("error.offline"));
    setBusy(true);
    const res = await orOffline(undoImport(slug, id));
    setBusy(false);
    if (!res.ok || !res.data) {
      const code = res.errorBody?.code;
      setError(
        code === "lists_locked" || code === "later_first"
          ? t(`error.${code}`)
          : t(res.status === 403 ? "error.forbidden" : notSure(res.status) ? "error.unsure" : "error.failed"),
      );
      // Somebody else may have brought in a file since the list was read.
      if (code === "later_first" || notSure(res.status)) await load();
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
      row.pages > 0 && t("addedPages", { count: row.pages }),
      row.changed > 0 && t("changed", { count: row.changed }),
    ]
      .filter(Boolean)
      .join(" ");

  /** Names also go one by one, or all at once: then the file did more than there is now. */
  const whatIsLeft = (row: PastImport): string => {
    const left = stillThere(row);
    if (left.length === 0) return row.undone_at ? "" : t("gone");
    if (!row.undone_at && !lessThanCame(row)) return "";
    return t("still", { what: left.map((what) => t(`part.${what}`, { count: row.still[what] })).join(", ") });
  };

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
        <div ref={answer} role="status" className="space-y-2 rounded-lg bg-muted/50 p-3 text-base">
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
              {done.kept.some((k) => k.reason === "drawn") && <p className="font-semibold">{t("keptDrawn")}</p>}
            </>
          )}
        </div>
      )}
      {error && (
        <div ref={answer} role="alert" className="text-base font-semibold text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      <ul className="space-y-3">
        {rows.slice(0, all ? undefined : FIRST).map((row) => {
          const left = stillThere(row).length > 0;
          const now = whatIsLeft(row);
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
              {now && <p className="font-semibold">{now}</p>}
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
      {!all && rows.length > FIRST && (
        <button type="button" onClick={() => setAll(true)} className={PLAIN_BUTTON}>
          {t("showAll", { count: rows.length })}
        </button>
      )}
      <div className="space-y-3 border-t border-border pt-4">
        <p>{t("allAtOnce")}</p>
        <Link href={removeHref} className={PLAIN_BUTTON}>
          <Trash2 className="h-5 w-5" aria-hidden="true" />
          {t("allAtOnceGo")}
        </Link>
      </div>
    </section>
  );
}
