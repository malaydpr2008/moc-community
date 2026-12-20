"use client";

import { ArrowLeft } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { MatchScorerPanel } from "@/components/domain/MatchScorerPanel";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import { fetchMatchDetail } from "@/lib/events/api";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { enqueueMatchMutation } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";

export default function MatchScorerPage() {
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const t = useTranslations("scorer");
  const locale = useLocale();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [match, setMatch] = useState<LocalMatchRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      const cached = await localDb.matches.get(matchId);
      if (active && cached) {
        setMatch(cached);
        setLoading(false);
      }

      if (typeof navigator === "undefined" || navigator.onLine) {
        const res = await fetchMatchDetail(matchId);
        if (active && res.ok && res.data) {
          const rec = res.data as unknown as LocalMatchRecord;
          // Preserve local unsynced edits if outbox has pending mutations for this match
          const pending = await localDb.sync_outbox
            .where("entity_id")
            .equals(matchId)
            .filter((i) => i.status !== "REJECTED")
            .count();
          if (pending === 0) {
            setMatch(rec);
            await localDb.matches.put(rec).catch(() => {});
          }
        }
      }
      if (active) setLoading(false);
    }
    if (matchId) void load();
    return () => {
      active = false;
    };
  }, [matchId]);

  if (loading && !match) {
    return <div className="h-64 animate-pulse rounded-xl border border-border bg-card" />;
  }

  if (!match) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-sm text-muted-foreground">{t("matchNotFound")}</p>
        <Link href="/work" className="mt-4 inline-flex text-sm font-semibold text-primary">
          {t("backToWork")}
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
    setSaving(true);
    setToast(null);
    try {
      const updatedLocal: LocalMatchRecord = {
        ...match,
        score_payload: result.score_payload,
        status: result.status,
        winner_side: result.winner_side,
        is_draw: result.is_draw,
        notes: result.notes,
      };
      await enqueueMatchMutation({
        entityId: match.id,
        baseVersion: match.version ?? 1,
        payload: {
          score_payload: result.score_payload,
          status: result.status,
          winner_side: result.winner_side,
          is_draw: result.is_draw,
          notes: result.notes,
        },
        localRecord: updatedLocal,
        summary: `${match.module_name || "Match"}: ${match.side_a_name} vs ${match.side_b_name} (${result.status})`,
      });
      setMatch(updatedLocal);
      await refreshLocalState();

      if (isOnline) {
        await syncNow();
        const refreshed = await localDb.matches.get(match.id);
        if (refreshed) setMatch(refreshed);
        setToast(t("savedAndSynced"));
      } else {
        setToast(t("savedLocallyPending"));
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div className="flex items-center justify-between gap-3">
        <Link
          href={
            match.festival_slug && match.module_slug
              ? `/events/${match.festival_slug}/activities/${match.module_slug}`
              : "/work"
          }
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("back")}
        </Link>
        {match.court_or_table && (
          <span className="rounded-full bg-muted px-3 py-1 text-xs font-bold">
            {match.court_or_table}
          </span>
        )}
      </div>

      <div>
        <div className="text-xs font-semibold text-primary uppercase">
          {pickField(locale, match, "module_name")} • {pickField(locale, match, "category_name")} •{" "}
          {match.round_label}
        </div>
        <h1 className="mt-1 font-heading text-2xl font-extrabold text-foreground">
          {match.side_a_name} vs {match.side_b_name}
        </h1>
      </div>

      {/* Spec 017: team games pick each side's playing players first. */}
      <LineupLink
        matchId={match.id}
        registrationIds={[match.side_a_registration_id, match.side_b_registration_id].filter(Boolean).join(",")}
      />

      {/* Spec 018: innings games can fill a full scorecard. */}
      {match.module_template_type === "CRICKET_INNINGS" && <ScorecardLink matchId={match.id} />}

      {toast && (
        <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
          {toast}
        </div>
      )}

      <MatchScorerPanel
        templateType={match.module_template_type || "SETS_POINTS"}
        templateConfig={match.module_template_config || {}}
        sideAName={match.side_a_name}
        sideBName={match.side_b_name}
        initialPayload={match.score_payload || {}}
        initialNotes={match.notes || ""}
        isKnockout={
          match.category_format === "KNOCKOUT" ||
          (match.category_format === "GROUPS_KNOCKOUT" && match.stage !== "GROUP")
        }
        saving={saving}
        onSave={handleSave}
      />
    </div>
  );
}

function LineupLink({ matchId, registrationIds }: { matchId: string; registrationIds: string }) {
  const tl = useTranslations("teams.lineup");
  const [isTeam, setIsTeam] = useState(false);
  useEffect(() => {
    const ids = registrationIds.split(",").filter(Boolean);
    void localDb.registrations.bulkGet(ids).then((rows) => setIsTeam(rows.some((r) => (r?.team_members?.length ?? 0) > 0)));
  }, [registrationIds]);
  if (!isTeam) return null;
  return (
    <Link
      href={`/work/lineup/${matchId}`}
      className="flex min-h-12 items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 text-base font-semibold text-primary hover:bg-primary/10"
    >
      {tl("open")}
    </Link>
  );
}


function ScorecardLink({ matchId }: { matchId: string }) {
  const ts = useTranslations("scorecard");
  return (
    <Link
      href={`/work/scorecard/${matchId}`}
      className="flex min-h-12 items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 text-base font-semibold text-primary hover:bg-primary/10"
    >
      {ts("open")}
    </Link>
  );
}
