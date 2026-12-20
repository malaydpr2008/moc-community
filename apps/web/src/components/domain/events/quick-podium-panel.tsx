"use client";

import type { EventRegistrationPublic } from "@moc-community/api-client";
import { Award, Check, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import {
  clearCategoryPodium,
  fetchCategoryDetail,
  fetchCategoryPodium,
  saveCategoryPodium,
} from "@/lib/events/api";

/**
 * Spec 022 FR-006: pick 1st, 2nd, and up to two 3rd-place winners directly from a
 * category's participant list and publish them without needing match-by-match scores.
 */
export function QuickPodiumPanel({
  categoryId,
  listName,
  onChanged,
}: {
  categoryId: string;
  listName: string;
  onChanged?: () => void | Promise<void>;
}) {
  const t = useTranslations("quickPodium");
  const [entries, setEntries] = useState<EventRegistrationPublic[]>([]);
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  const [thirdA, setThirdA] = useState("");
  const [thirdB, setThirdB] = useState("");
  const [published, setPublished] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [detailRes, podRes] = await Promise.all([
      fetchCategoryDetail(categoryId),
      fetchCategoryPodium(categoryId),
    ]);
    if (detailRes.ok && detailRes.data) {
      const regs = (detailRes.data.registrations ?? []) as unknown as EventRegistrationPublic[];
      setEntries(regs.filter((r) => r.status === "REGISTERED" || r.status === "CHECKED_IN"));
    }
    if (podRes.ok && podRes.data) {
      setPublished(Boolean(podRes.data.winners_published));
      const places = podRes.data.places ?? [];
      setFirst(places.find((p) => p.rank === 1)?.registration_id ?? "");
      setSecond(places.find((p) => p.rank === 2)?.registration_id ?? "");
      const thirds = places.filter((p) => p.rank === 3);
      setThirdA(thirds[0]?.registration_id ?? "");
      setThirdB(thirds[1]?.registration_id ?? "");
    }
    setLoading(false);
  }, [categoryId]);

  useEffect(() => {
    setLoading(true);
    void load();
  }, [load]);

  const handleSave = async () => {
    const places: Array<{ rank: 1 | 2 | 3; registration_id: string }> = [];
    if (first) places.push({ rank: 1, registration_id: first });
    if (second) places.push({ rank: 2, registration_id: second });
    if (thirdA) places.push({ rank: 3, registration_id: thirdA });
    if (thirdB) places.push({ rank: 3, registration_id: thirdB });
    if (places.length === 0) {
      setError(t("pickAtLeastOne"));
      return;
    }
    const ids = places.map((p) => p.registration_id);
    if (new Set(ids).size !== ids.length) {
      setError(t("duplicateWinner"));
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await saveCategoryPodium(categoryId, places, true);
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(res.error || t("saveError"));
      return;
    }
    setPublished(res.data.winners_published);
    setNotice(t("publishedNote"));
    await onChanged?.();
  };

  const handleClear = async () => {
    setConfirmClear(false);
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await clearCategoryPodium(categoryId);
    setBusy(false);
    if (!res.ok) {
      setError(res.error || t("saveError"));
      return;
    }
    setFirst("");
    setSecond("");
    setThirdA("");
    setThirdB("");
    setPublished(false);
    setNotice(t("clearedNote"));
    await onChanged?.();
  };

  if (loading) {
    return <div className="h-32 animate-pulse rounded-xl bg-muted" />;
  }

  return (
    <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="flex items-center gap-2 font-heading text-lg font-bold">
            <Award className="h-5 w-5 text-amber-500" />
            {listName}
          </h3>
          <p className="text-sm text-muted-foreground">{t("hint")}</p>
        </div>
        {published && (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
            <Check className="h-3.5 w-3.5" />
            {t("publishedBadge")}
          </span>
        )}
      </div>

      {entries.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-4 text-sm text-muted-foreground">
          {t("noEntries")}
        </p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <PlaceSelect label={t("first")} value={first} onChange={setFirst} entries={entries} noneLabel={t("none")} />
          <PlaceSelect label={t("second")} value={second} onChange={setSecond} entries={entries} noneLabel={t("none")} />
          <PlaceSelect label={t("third")} value={thirdA} onChange={setThirdA} entries={entries} noneLabel={t("none")} />
          <PlaceSelect label={t("thirdJoint")} value={thirdB} onChange={setThirdB} entries={entries} noneLabel={t("none")} />
        </div>
      )}

      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm font-semibold text-destructive">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-sm font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      )}

      {entries.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSave()}
            className="inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50 sm:flex-none"
          >
            <Check className="h-5 w-5" />
            {t("publishWinners")}
          </button>
          {published && (
            <button
              type="button"
              disabled={busy}
              onClick={() => setConfirmClear(true)}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold text-muted-foreground hover:border-destructive hover:text-destructive"
            >
              <Trash2 className="h-4 w-4" />
              {t("clear")}
            </button>
          )}
        </div>
      )}

      {confirmClear && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">{t("confirmClear", { list: listName })}</p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleClear()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {t("clear")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmClear(false)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function PlaceSelect({
  label,
  value,
  onChange,
  entries,
  noneLabel,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  entries: EventRegistrationPublic[];
  noneLabel: string;
}) {
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
      >
        <option value="">{noneLabel}</option>
        {entries.map((entry) => (
          <option key={entry.id} value={entry.id}>
            {entry.display_name}
          </option>
        ))}
      </select>
    </label>
  );
}
