"use client";

import { apiFetch, type FestivalDetail } from "@moc-community/api-client";
import { ArrowLeft, EyeOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { ReadyPanel } from "@/components/domain/events/ready-panel";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchFestivalDetail, updateCategory } from "@/lib/events/api";
import {
  changesOf,
  hasChanges,
  toDraft,
  type GameChanges,
  type GameDraft,
  type GroupDraft,
} from "@/lib/events/games-setup";
import { hideEmptyGroups } from "@/lib/events/invoice-api";
import { pickField } from "@/lib/pick";

const INPUT = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";

/** Every game of the event on one screen: kind, fee, last date, groups and places. */
export function GamesSetup({ slug }: { slug: string }) {
  const t = useTranslations("gamesSetup");
  const locale = useLocale();
  const [festival, setFestival] = useState<FestivalDetail | null | undefined>(undefined);
  const [drafts, setDrafts] = useState<Record<string, GameDraft>>({});
  const [busy, setBusy] = useState(false);
  const [askHide, setAskHide] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loads, setLoads] = useState(0);

  const load = useCallback(
    async (keepDrafts?: Record<string, GameDraft>) => {
      const res = await orOffline(fetchFestivalDetail(slug));
      if (!res.ok || !res.data) {
        setFestival((prev) => prev ?? null);
        return;
      }
      setFestival(res.data);
      setDrafts({
        ...Object.fromEntries(res.data.modules.map((m) => [m.id, toDraft(m)])),
        ...keepDrafts,
      });
      setLoads((n) => n + 1);
    },
    [slug],
  );

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (loads !== 1 || !window.location.hash) return;
    document
      .getElementById(decodeURIComponent(window.location.hash.slice(1)))
      ?.scrollIntoView({ block: "start" });
  }, [loads]);

  const edit = (id: string, patch: Partial<GameDraft>) => {
    setNotice(null);
    setDrafts((prev) => ({ ...prev, [id]: { ...prev[id], ...patch } }));
  };
  const editGroup = (id: string, group: string, patch: Partial<GroupDraft>) => {
    setNotice(null);
    setDrafts((prev) => ({
      ...prev,
      [id]: {
        ...prev[id],
        groups: { ...prev[id].groups, [group]: { ...prev[id].groups[group], ...patch } },
      },
    }));
  };

  const save = async () => {
    if (!festival) return;
    setError(null);
    setNotice(null);
    const todo: [string, string, GameChanges][] = [];
    for (const mod of festival.modules) {
      const draft = drafts[mod.id];
      if (!draft) continue;
      const name = pickField(locale, mod, "name");
      const changes = changesOf(mod, draft);
      if (changes === "fee" || changes === "places") {
        setError(`${name}: ${t(changes === "fee" ? "badFee" : "badPlaces")}`);
        document.getElementById(mod.slug ?? "")?.scrollIntoView({ block: "center" });
        return;
      }
      if (hasChanges(changes)) todo.push([mod.id, name, changes]);
    }
    if (todo.length === 0) {
      setNotice(t("nothingChanged"));
      return;
    }
    setBusy(true);
    const failed: string[] = [];
    const keep: Record<string, GameDraft> = {};
    for (const [id, name, changes] of todo) {
      let ok = true;
      if (Object.keys(changes.game).length > 0) {
        const res = await orOffline(
          apiFetch(`/api/v1/modules/${id}/`, {
            method: "PATCH",
            body: JSON.stringify(changes.game),
          }),
        );
        ok = res.ok;
      }
      for (const [group, change] of Object.entries(changes.groups)) {
        if (!ok) break;
        ok = (await orOffline(updateCategory(group, change))).ok;
      }
      if (!ok) {
        failed.push(name);
        keep[id] = drafts[id];
      }
    }
    await load(keep);
    setBusy(false);
    if (failed.length > 0) setError(t("notSaved", { games: failed.join(", ") }));
    else setNotice(t("saved"));
  };

  const hideEmpty = async () => {
    setAskHide(false);
    setBusy(true);
    setError(null);
    const res = await orOffline(hideEmptyGroups(slug));
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(t("hideFailed"));
      return;
    }
    setNotice(
      res.data.games_left_open.length > 0
        ? t("hiddenSome", { count: res.data.hidden, games: res.data.games_left_open.join(", ") })
        : t("hidden", { count: res.data.hidden }),
    );
    await load();
  };

  if (festival === undefined) {
    return <div className="mx-auto h-64 max-w-3xl animate-pulse rounded-xl border border-border bg-card" />;
  }

  const back = (
    <Link
      href={`/work/events/${slug}`}
      className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="h-5 w-5" aria-hidden="true" />
      {t("back")}
    </Link>
  );

  if (!festival) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        {back}
        <p role="alert" className="rounded-xl border border-border bg-card p-5 text-base">
          {t("loadFailed")}
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5 pb-28">
      {back}
      <header className="space-y-1">
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        <p className="text-base text-muted-foreground">{pickField(locale, festival, "title")}</p>
      </header>

      <ReadyPanel slug={slug} refreshKey={loads} />

      <section className="space-y-2 rounded-2xl border border-border bg-card p-4">
        <p className="text-base">{t("hideHint")}</p>
        {askHide ? (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void hideEmpty()}
              className="min-h-12 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground"
            >
              {t("hideYes")}
            </button>
            <button
              type="button"
              onClick={() => setAskHide(false)}
              className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
            >
              {t("cancel")}
            </button>
          </div>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => setAskHide(true)}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
          >
            <EyeOff className="h-5 w-5" aria-hidden="true" />
            {t("hideEmpty")}
          </button>
        )}
      </section>

      {festival.modules.length === 0 && (
        <p className="rounded-xl border border-dashed border-border p-6 text-center text-base">
          {t("noGames")}
        </p>
      )}

      {festival.modules.map((mod) => {
        const draft = drafts[mod.id];
        if (!draft) return null;
        const isFun = draft.kind === "FUN";
        return (
          <section
            key={mod.id}
            id={mod.slug}
            className="scroll-mt-24 space-y-4 rounded-2xl border border-border bg-card p-4"
          >
            <h2 className="font-heading text-lg font-bold">{pickField(locale, mod, "name")}</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("kind")}</span>
                <select
                  value={draft.kind}
                  onChange={(e) => edit(mod.id, { kind: e.target.value })}
                  className={INPUT}
                >
                  <option value="GAME">{t("kinds.GAME")}</option>
                  <option value="FUN">{t("kinds.FUN")}</option>
                  <option value="CULTURAL">{t("kinds.CULTURAL")}</option>
                  {draft.kind === "OTHER" && <option value="OTHER">{t("kinds.OTHER")}</option>}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("fee")}</span>
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  value={draft.fee}
                  onChange={(e) => edit(mod.id, { fee: e.target.value })}
                  className={INPUT}
                />
              </label>
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("lastDate")}</span>
                <input
                  type="date"
                  value={draft.lastDate}
                  onChange={(e) => edit(mod.id, { lastDate: e.target.value })}
                  className={INPUT}
                />
              </label>
            </div>
            <p className="text-base text-muted-foreground">
              {t(isFun ? "funHint" : draft.kind === "GAME" ? "mainHint" : "culturalHint")}
            </p>
            <label className="flex min-h-12 cursor-pointer items-center gap-3 text-base font-medium">
              <input
                type="checkbox"
                checked={draft.onForm}
                onChange={(e) => edit(mod.id, { onForm: e.target.checked })}
                className="h-6 w-6 shrink-0"
              />
              {t("onForm")}
            </label>

            {(mod.categories ?? []).length === 0 ? (
              <p className="text-base">
                {t("noGroups")}{" "}
                <Link
                  href={`/work/events/${slug}?tab=lists`}
                  className="font-semibold text-primary underline"
                >
                  {t("addGroups")}
                </Link>
              </p>
            ) : (
              <ul className="divide-y divide-border border-t border-border">
                {mod.categories.map((cat) => {
                  const group = draft.groups[cat.id];
                  if (!group) return null;
                  return (
                    <li key={cat.id} className="flex flex-wrap items-center gap-3 py-2">
                      <label className="flex min-h-12 min-w-0 flex-1 basis-56 cursor-pointer items-center gap-3 text-base">
                        <input
                          type="checkbox"
                          checked={group.open}
                          onChange={(e) => editGroup(mod.id, cat.id, { open: e.target.checked })}
                          className="h-6 w-6 shrink-0"
                        />
                        <span className="min-w-0 break-words">
                          <strong>{pickField(locale, cat, "name")}</strong>{" "}
                          <span className="text-muted-foreground">
                            {t("entries", { count: cat.registrations_count ?? 0 })}
                          </span>
                        </span>
                      </label>
                      {!isFun && (
                        <label className="flex items-center gap-2 text-base">
                          {t("places")}
                          <input
                            type="number"
                            inputMode="numeric"
                            min={1}
                            placeholder={t("noLimit")}
                            value={group.places}
                            onChange={(e) => editGroup(mod.id, cat.id, { places: e.target.value })}
                            className="min-h-12 w-28 rounded-lg border border-border bg-background px-3 text-base"
                          />
                        </label>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        );
      })}

      <div className="sticky bottom-20 z-20 space-y-2 rounded-2xl border border-border bg-card p-3 shadow-lg lg:bottom-4">
        {error && (
          <p role="alert" className="text-base font-semibold text-rose-700 dark:text-rose-300">
            {error}
          </p>
        )}
        {notice && (
          <p role="status" className="text-base font-semibold text-emerald-800 dark:text-emerald-200">
            {notice}
          </p>
        )}
        <button
          type="button"
          disabled={busy}
          onClick={() => void save()}
          className="min-h-12 w-full rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-60"
        >
          {busy ? t("saving") : t("save")}
        </button>
      </div>
    </div>
  );
}
