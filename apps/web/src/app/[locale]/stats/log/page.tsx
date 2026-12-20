"use client";

import { apiFetch, type DirectoryMember } from "@moc-community/api-client";
import { ArrowLeft } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { MatchScorerPanel } from "@/components/domain/MatchScorerPanel";
import { useSync } from "@/components/domain/sync-provider";
import { Link, useRouter } from "@/i18n/routing";
import { createCasualMatchApi, fetchLibrary } from "@/lib/events/api";
import { type ActivityType, casualGames, readCasualList, saveCasualList } from "@/lib/library";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { enqueueMatchMutation, generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";

export default function NewCasualMatchPage() {
  const t = useTranslations("casual");
  const locale = useLocale();
  const router = useRouter();
  const { session } = useAuth();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [games, setGames] = useState<ActivityType[]>([]);
  const [presetKey, setPresetKey] = useState("");
  const [directoryMembers, setDirectoryMembers] = useState<DirectoryMember[]>([]);
  const [opponentMemberId, setOpponentMemberId] = useState("");
  const [opponentName, setOpponentName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Spec 011: the games come from the library; the last list is kept for offline use.
  useEffect(() => {
    const saved = casualGames(readCasualList());
    if (saved.length) setGames(saved);
    void fetchLibrary<ActivityType>("activities").then((res) => {
      if (!res.ok || !res.data) return;
      const list = casualGames(res.data);
      setGames(list);
      saveCasualList(list);
    });
  }, []);
  useEffect(() => {
    if (games.length && !games.some((g) => g.slug === presetKey)) setPresetKey(games[0].slug);
  }, [games, presetKey]);

  useEffect(() => {
    async function loadDir() {
      const cached = await localDb.members.where("scope").equals("directory").toArray();
      if (cached.length > 0) {
        setDirectoryMembers(cached as unknown as DirectoryMember[]);
      }
      if (typeof navigator !== "undefined" && navigator.onLine) {
        const res = await apiFetch<DirectoryMember[]>("/api/v1/directory/");
        if (res.ok && res.data) setDirectoryMembers(res.data);
      }
    }
    if (session?.authenticated) void loadDir();
  }, [session?.authenticated]);

  const activePreset = games.find((g) => g.slug === presetKey) ?? games[0];
  const presetConfig = (activePreset?.template_config ?? {}) as Record<string, unknown>;

  const sideAName = session?.profile?.full_name || "You";
  const selectedDirMember = directoryMembers.find((m) => m.id === opponentMemberId);
  const sideBName = selectedDirMember?.full_name || opponentName.trim() || t("opponentPlaceholder");

  if (!session?.authenticated) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-sm text-muted-foreground">{t("signInRequired")}</p>
        <Link
          href="/auth/login"
          className="mt-4 inline-flex min-h-11 items-center rounded-lg bg-primary px-5 py-2 text-sm font-semibold text-primary-foreground"
        >
          {t("signIn")}
        </Link>
      </div>
    );
  }

  const handleSave = async (result: {
    score_payload: Record<string, unknown>;
    status: "IN_PROGRESS" | "COMPLETED" | "WALKOVER";
    winner_side: "" | "A" | "B";
    is_draw: boolean;
    notes: string;
  }) => {
    setError(null);
    setNotice(null);
    if (!activePreset) return;
    if (!opponentMemberId && !opponentName.trim()) {
      setError(t("opponentRequiredError"));
      return;
    }

    setSaving(true);
    try {
      const targetStatus = result.status === "WALKOVER" ? "COMPLETED" : result.status;
      if (isOnline) {
        const res = await createCasualMatchApi({
          game_preset: presetKey,
          opponent_member_id: opponentMemberId || null,
          opponent_name: opponentMemberId ? "" : opponentName.trim(),
          score_payload: result.score_payload,
          winner_side: result.winner_side,
          status: targetStatus,
          notes: result.notes,
        });
        if (res.ok && res.data) {
          await localDb.matches.put(res.data as unknown as LocalMatchRecord).catch(() => {});
          router.push("/stats");
          return;
        }
        if (res.status >= 400 && res.status < 500) {
          setError(res.error || t("saveFailed"));
          return;
        }
      }

      // Offline-first fallback: enqueue via MatchSyncHandler with casual_preset
      const matchId = generateUuidV4();
      const localRecord: LocalMatchRecord = {
        id: matchId,
        category_id: "",
        module_name: activePreset.name ?? "",
        module_name_hi: activePreset.name_hi ?? "",
        module_slug: activePreset.slug,
        module_template_type: String(activePreset.template_type ?? ""),
        module_template_config: presetConfig,
        is_casual: true,
        round_label: "Casual",
        round_number: 1,
        side_a_name: sideAName,
        side_b_name: sideBName,
        score_payload: result.score_payload,
        winner_side: result.winner_side,
        is_draw: result.is_draw,
        status: targetStatus,
        notes: result.notes,
        version: 0,
      };
      await enqueueMatchMutation({
        entityId: matchId,
        baseVersion: 0,
        payload: {
          is_casual: true,
          casual_preset: presetKey,
          opponent_member_id: opponentMemberId || null,
          opponent_name: opponentMemberId ? "" : opponentName.trim(),
          score_payload: result.score_payload,
          winner_side: result.winner_side,
          status: targetStatus,
          notes: result.notes,
        },
        localRecord,
        summary: `Casual ${activePreset.name}: ${sideAName} vs ${sideBName}`,
      });
      await refreshLocalState();
      if (isOnline) void syncNow();
      setNotice(t("savedOfflineNotice"));
      router.push("/stats");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Link
        href="/stats"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("backToCasual")}
      </Link>

      <div>
        <h1 className="font-heading text-2xl font-extrabold text-foreground">
          {t("logCasualMatch")}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("newSubtitle")}</p>
      </div>

      {/* Game & Opponent Setup */}
      <div className="space-y-4 rounded-xl border border-border bg-card p-5 shadow-xs">
        <div>
          <label className="text-xs font-semibold text-muted-foreground uppercase">
            {t("selectGame")}
          </label>
          <div className="mt-2 flex flex-wrap gap-2">
            {games.map((p) => (
              <button
                key={p.slug}
                type="button"
                onClick={() => setPresetKey(p.slug)}
                className={`min-h-12 rounded-full px-4 text-sm font-semibold ${
                  presetKey === p.slug
                    ? "bg-primary text-primary-foreground"
                    : "border border-border bg-background text-muted-foreground"
                }`}
              >
                {p.icon ? `${p.icon} ` : ""}
                {pickField(locale, p, "name")}
              </button>
            ))}
          </div>
          {games.length === 0 && (
            <p className="mt-2 text-sm text-muted-foreground">{t("noGamesYet")}</p>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase">
              {t("pickDirectoryOpponent")}
            </label>
            <select
              value={opponentMemberId}
              onChange={(e) => setOpponentMemberId(e.target.value)}
              className="mt-1 min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm"
            >
              <option value="">{t("quickOpponentOption")}</option>
              {directoryMembers
                .filter((m) => m.id !== session.profile?.id)
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.full_name}
                    {m.age_group ? ` (${m.age_group})` : ""}
                  </option>
                ))}
            </select>
          </div>

          {!opponentMemberId && (
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase">
                {t("quickOpponentName")}
              </label>
              <input
                type="text"
                value={opponentName}
                onChange={(e) => setOpponentName(e.target.value)}
                placeholder={t("opponentPlaceholder")}
                className="mt-1 min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm"
              />
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-2.5 text-sm font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm font-medium text-amber-800">
          {notice}
        </div>
      )}

      {activePreset && (
      <MatchScorerPanel
        key={presetKey}
        templateType={String(activePreset.template_type ?? "")}
        templateConfig={presetConfig}
        sideAName={sideAName}
        sideBName={sideBName}
        initialPayload={{}}
        saving={saving}
        onSave={handleSave}
      />
      )}
    </div>
  );
}
