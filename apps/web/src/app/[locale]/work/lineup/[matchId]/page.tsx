"use client";

import type { AuthSession } from "@moc-community/api-client";
import { ArrowDown, ArrowLeft, ArrowUp, CloudOff, Lock, ShieldAlert } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState, useRef } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { useBackOnline } from "@/hooks/use-back-online";
import { btn, primary } from "@/components/domain/teams/team-bits";
import { useRouter } from "@/i18n/routing";
import { NOT_REACHED, SIGN_IN_AGAIN } from "@/lib/direct-save";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { addProblem } from "@/lib/entry-players";
import { fetchFestivalDetail, fetchMatchDetail } from "@/lib/events/api";
import { changedFields, movePlayer, setMark, startFromSquad, togglePlayer, type Lineup } from "@/lib/lineup";
import {
  localDb,
  type LocalLineupRecord,
  type LocalMatchRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import {
  dismissRejectedMutation,
  enqueueEntryPlayer,
  saveAnswer,
  enqueueLineupMutation,
  generateUuidV4,
  localRegistration,
  pullBriefly,
} from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { CHANGED_MEANWHILE, seenValues } from "@/lib/seen";
import { roleLabel } from "@/lib/teams";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type Side = "A" | "B";
type EntriesOpen = { groupOpen: boolean; closesAt: string | null };

function canOverrideNotLive(session: AuthSession, festivalId?: string | null): boolean {
  if (session.is_global_admin) return true;
  const roles = session.profile?.roles ?? [];
  return roles.some(
    (r) =>
      r.role === "ADMIN" ||
      (r.role === "ORGANIZER" &&
        (!r.scope_festival_id || !festivalId || String(r.scope_festival_id) === String(festivalId))),
  );
}

/** Spec 017 Part C: the playing XI of each side; works offline and syncs later. */
export default function LineupPage() {
  const t = useTranslations("teams.lineup");
  const tLive = useTranslations("live");
  const locale = useLocale();
  const router = useRouter();
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const { session, isLoading } = useAuth();
  const { lastSyncedAt } = useSync();
  const [match, setMatch] = useState<LocalMatchRecord | null>(null);
  const [regs, setRegs] = useState<Record<Side, LocalRegistrationRecord | undefined>>({ A: undefined, B: undefined });
  const [lineups, setLineups] = useState<Record<Side, LocalLineupRecord | undefined>>({ A: undefined, B: undefined });
  const [moduleLiveStatus, setModuleLiveStatus] = useState<string | null>(null);
  const [isCasual, setIsCasual] = useState(false);
  const [entries, setEntries] = useState<EntriesOpen>({ groupOpen: true, closesAt: null });
  const [loaded, setLoaded] = useState(false);

  /** The squads as they are on this phone now (a player was added or refused). */
  const refreshSquads = async () => {
    const [a, b] = await Promise.all([
      regs.A ? localRegistration(regs.A.id) : undefined,
      regs.B ? localRegistration(regs.B.id) : undefined,
    ]);
    setRegs((cur) => ({ A: a ?? cur.A, B: b ?? cur.B }));
  };

  const load = useCallback(async () => {
    let m = await localDb.matches.get(matchId);
    if (!m && navigator.onLine) {
      await pullBriefly();
      m = await localDb.matches.get(matchId);
      if (!m) {
        const res = await orOffline(fetchMatchDetail(matchId));
        if (res.ok && res.data) m = res.data as unknown as LocalMatchRecord;
      }
    }
    setMatch(m ?? null);
    if (m) {
      const [a, b] = await Promise.all([
        m.side_a_registration_id ? localRegistration(m.side_a_registration_id) : undefined,
        m.side_b_registration_id ? localRegistration(m.side_b_registration_id) : undefined,
      ]);
      setRegs({ A: a, B: b });
      const [group, game, event] = await Promise.all([
        localDb.categories.get(m.category_id),
        m.module_id ? localDb.modules.get(m.module_id) : undefined,
        m.festival_id ? localDb.festivals.get(m.festival_id) : undefined,
      ]);
      setEntries({
        groupOpen: group?.registration_open ?? true,
        closesAt: game?.entries_close_at ?? event?.entries_close_at ?? null,
      });
      const rows = await localDb.lineups.where("match_id").equals(matchId).toArray();
      setLineups({ A: rows.find((r) => r.side === "A"), B: rows.find((r) => r.side === "B") });
      if (m.is_casual) {
        setIsCasual(true);
        setModuleLiveStatus("LIVE");
      } else {
        if (m.festival_id) {
          const fest = await localDb.festivals.get(m.festival_id).catch(() => undefined);
          if (fest?.is_casual_bucket) {
            setIsCasual(true);
            setModuleLiveStatus("LIVE");
          }
        }
        if (m.module_id) {
          const mod = await localDb.modules.get(m.module_id).catch(() => undefined);
          if (mod?.live_status) setModuleLiveStatus(mod.live_status);
        }
        if ((typeof navigator === "undefined" || navigator.onLine) && m.festival_slug && m.module_id) {
          const festRes = await fetchFestivalDetail(m.festival_slug).catch(() => null);
          if (festRes?.ok && festRes.data) {
            setIsCasual(Boolean(festRes.data.is_casual_bucket));
            const found = (festRes.data.modules ?? []).find((x) => x.id === m.module_id);
            if (found) setModuleLiveStatus(found.live_status ?? null);
          }
        }
      }
    }
    setLoaded(true);
  }, [matchId]);

  useEffect(() => {
    if (!isLoading && session.authenticated && matchId) void load();
  }, [isLoading, session.authenticated, matchId, load]);

  // On a new phone the match can be here before its players. Fill them in once they arrive.
  const noPlayers = match !== null && !regs.A && !regs.B;
  useEffect(() => {
    if (noPlayers && lastSyncedAt) void load();
  }, [noPlayers, lastSyncedAt, load]);

  // Opened without internet and the match wasn't on this phone: get it once the internet is back.
  // A match already open is left alone, so an XI not saved yet stays.
  useBackOnline(async () => {
    if (session.authenticated && !match) await load();
  });

  const myTeams = useMemo(
    () =>
      new Set(
        (session.profile?.roles ?? [])
          .filter((r) => r.role === "TEAM_MANAGER" && r.scope_team_id)
          .map((r) => String(r.scope_team_id)),
      ),
    [session.profile],
  );

  if (isLoading || !session.authenticated) return null;
  if (!loaded) return <LoadingBox className="mx-auto h-96 max-w-xl rounded-xl bg-secondary" />;

  const canOverride = canOverrideNotLive(session, match?.festival_id);
  const nonLive = !isCasual && Boolean(moduleLiveStatus && moduleLiveStatus !== "LIVE");
  const lockedForUser = nonLive && !canOverride;
  const nonLiveMessage =
    moduleLiveStatus === "COMPLETED" ? tLive("activityEnded") : tLive("activityNotLive");

  const canEdit = (side: Side) => {
    const reg = regs[side];
    if (!reg || lockedForUser) return false;
    if (session.has_workspace_access) return true;
    return Boolean(reg.lasting_team_id && myTeams.has(reg.lasting_team_id) && match?.status !== "COMPLETED");
  };

  return (
    <div className="mx-auto max-w-2xl space-y-4 pb-8">
      <button
        type="button"
        onClick={() => router.back()}
        className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </button>
      {!match ? (
        <p className="rounded-xl border border-border bg-card p-5 text-base">{t("notFound")}</p>
      ) : (
        <>
          <div>
            <p className="text-sm font-semibold text-primary">
              {pickField(locale, match, "module_name")} · {pickField(locale, match, "category_name")} ·{" "}
              {pickField(locale, match, "round_label")}
            </p>
            <h1 className="font-heading text-2xl font-bold">
              {sideName(match.side_a_name, locale)} vs {sideName(match.side_b_name, locale)}
            </h1>
            <p className="text-base text-muted-foreground">{t("hint")}</p>
          </div>
          {lockedForUser && (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-base font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
            >
              <Lock className="mt-0.5 h-5 w-5 shrink-0" />
              <span>{nonLiveMessage}</span>
            </div>
          )}
          {nonLive && canOverride && (
            <div className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />
              <div>
                <p className="font-bold">{tLive("overrideBadge")}</p>
                <p className="text-sm">{nonLiveMessage}</p>
              </div>
            </div>
          )}
          {(["A", "B"] as const).map((side) =>
            regs[side]?.team_members?.length ? (
              <SideEditor
                key={side}
                match={match}
                side={side}
                reg={regs[side] as LocalRegistrationRecord}
                saved={lineups[side]}
                editable={canEdit(side)}
                nonLiveMessage={nonLiveMessage}
                onSaved={(rec) => setLineups((l) => ({ ...l, [side]: rec }))}
                organizer={canOverride}
                manager={Boolean(regs[side]?.lasting_team_id && myTeams.has(String(regs[side]?.lasting_team_id)))}
                entries={entries}
                onSquadChanged={() => void refreshSquads()}
              />
            ) : null,
          )}
        </>
      )}
    </div>
  );
}

function SideEditor({
  match,
  side,
  reg,
  saved,
  editable,
  nonLiveMessage,
  organizer,
  manager,
  entries,
  onSaved,
  onSquadChanged,
}: {
  match: LocalMatchRecord;
  side: Side;
  reg: LocalRegistrationRecord;
  saved: LocalLineupRecord | undefined;
  editable: boolean;
  nonLiveMessage: string;
  organizer: boolean;
  manager: boolean;
  entries: EntriesOpen;
  onSaved: (rec: LocalLineupRecord | undefined) => void;
  onSquadChanged: () => void;
}) {
  const t = useTranslations("teams.lineup");
  const tLive = useTranslations("live");
  const tReq = useTranslations("requests");
  const locale = useLocale();
  const { isOnline, syncNow, refreshLocalState } = useSync();
  const keepPicked = useRef(false);
  const squad = useMemo(
    () => (reg.team_members ?? []).filter((m) => m.member_id),
    [reg.team_members],
  );
  const limit = reg.lineup_size ?? null;
  const initial: Lineup = saved
    ? { players: saved.players, captain: saved.captain, keeper: saved.keeper }
    : startFromSquad(squad, limit);
  const [lineup, setLineup] = useState<Lineup>(initial);
  const [notice, setNotice] = useState<string | null>(null);
  const [lockNotice, setLockNotice] = useState<string | null>(null);
  const [pendingOverride, setPendingOverride] = useState<{
    record: LocalLineupRecord;
    changed: Array<"players" | "captain" | "keeper">;
    rejectedMutationId: string;
    prevSaved: LocalLineupRecord | undefined;
  } | null>(null);

  useEffect(() => {
    // After a save that did not reach the site the picked players stay, to save them again.
    if (keepPicked.current) keepPicked.current = false;
    else if (saved) setLineup({ players: saved.players, captain: saved.captain, keeper: saved.keeper });
  }, [saved]);

  const nameOf = (id: string) => squad.find((m) => m.member_id === id)?.display_name ?? "";
  const roles = reg.team_roles ?? [];
  const bench = squad.filter((m) => !lineup.players.includes(String(m.member_id)));
  const dirty = !saved || changedFields(saved, lineup).length > 0;

  // Spec 031: a player who turns up at the ground is added by name (a guest card is made).
  const [newName, setNewName] = useState("");
  const [adding, setAdding] = useState(false);
  const [addNote, setAddNote] = useState<string | null>(null);
  const whyNot = (name: string) =>
    addProblem({
      name,
      squadSize: reg.team_members?.length ?? 0,
      squadMax: reg.squad_max,
      hasTeamPage: Boolean(reg.lasting_team_id),
      organizer,
      manager,
      ...entries,
      now: Date.now(),
    });
  const addPlayer = async () => {
    const name = newName.trim();
    if (!name || adding) return;
    const problem = whyNot(name);
    if (problem) {
      setAddNote(t(`addProblem.${problem}`));
      return;
    }
    setAdding(true);
    setAddNote(null);
    try {
      const item = await enqueueEntryPlayer({
        registration: reg,
        name,
        summary: t("addSummary", { name, team: reg.display_name }),
      });
      setNewName("");
      await refreshLocalState();
      await syncNow().catch(() => null);
      const code = await saveAnswer(item.mutation_id);
      if (code) {
        await refreshLocalState();
        setNewName(name);
        setAddNote(t.has(`addProblem.${code}`) ? t(`addProblem.${code}`) : t("addProblem.other"));
      } else {
        setAddNote(t("added", { name }));
      }
      onSquadChanged();
    } catch {
      setAddNote(t("addProblem.other"));
    } finally {
      setAdding(false);
    }
  };

  const save = async (
    overrideNotLive = false,
    retryData?: {
      record: LocalLineupRecord;
      changed: Array<"players" | "captain" | "keeper">;
      prevSaved: LocalLineupRecord | undefined;
    },
  ) => {
    const prevSaved = retryData ? retryData.prevSaved : saved;
    const base: Lineup = prevSaved ?? { players: [], captain: "", keeper: "" };
    const changed = retryData
      ? retryData.changed
      : prevSaved
        ? changedFields(base, lineup)
        : (["players", "captain", "keeper"] as const).slice();
    if (changed.length === 0) return;
    const record: LocalLineupRecord = retryData
      ? retryData.record
      : {
          key: `${match.id}:${side}`,
          id: prevSaved?.id ?? generateUuidV4(),
          match_id: match.id,
          side,
          ...lineup,
          version: prevSaved?.version ?? 0,
        };
    setNotice(null);
    setLockNotice(null);

    let mutationId: string;
    if (overrideNotLive) {
      const nowIso = new Date().toISOString();
      const payload: Record<string, unknown> = {
        match_id: record.match_id,
        side: record.side,
        override_not_live: true,
      };
      const fieldTimestamps: Record<string, string> = {};
      for (const key of changed) {
        payload[key] = record[key];
        fieldTimestamps[key] = nowIso;
      }
      mutationId = generateUuidV4();
      await localDb.transaction(
        "rw",
        localDb.lineups,
        localDb.sync_outbox,
        localDb.sync_meta,
        async () => {
          await localDb.sync_meta.put({
            key: `outbox_prev:${mutationId}`,
            value: prevSaved ? { existed: true, record: prevSaved } : { existed: false },
          });
          await localDb.lineups.put({ ...record, updated_at: nowIso });
          await localDb.sync_outbox.put({
            mutation_id: mutationId,
            entity_type: "MatchLineup",
            entity_id: record.id,
            operation: "UPSERT",
            base_version: record.version ?? 0,
            payload,
            field_timestamps: fieldTimestamps,
            summary: t("summary", { team: reg.display_name, count: record.players.length }),
            created_at: nowIso,
            retry_count: 0,
            status: "QUEUED",
            direct_at: Date.now(),
            seen: seenValues(payload, prevSaved ?? null, true),
          });
        },
      );
    } else {
      const outboxItem = await enqueueLineupMutation({
        record,
        shown: prevSaved ?? null,
        changed: [...changed],
        summary: t("summary", { team: reg.display_name, count: record.players.length }),
      });
      mutationId = outboxItem.mutation_id;
    }

    onSaved(record);
    await refreshLocalState();
    await syncNow().catch(() => null);
    const afterOutbox = await localDb.sync_outbox.get(mutationId);
    if (afterOutbox) {
      const code = afterOutbox.status === "REJECTED" ? (afterOutbox.error_message ?? "").trim() : NOT_REACHED;
      if (code === "activity_not_live_confirm_override") {
        setPendingOverride({
          record,
          changed: [...changed],
          rejectedMutationId: mutationId,
          prevSaved,
        });
        return;
      }
      await dismissRejectedMutation(mutationId).catch(() => {});
      const now = code === CHANGED_MEANWHILE ? await localDb.lineups.get(record.key) : undefined;
      if (now) {
        onSaved(now);
      } else if (prevSaved) {
        keepPicked.current = code === NOT_REACHED || code === SIGN_IN_AGAIN;
        await localDb.lineups.put(prevSaved).catch(() => {});
        onSaved(prevSaved);
      } else {
        await localDb.lineups.delete(record.key).catch(() => {});
        onSaved(undefined);
      }
      const msg =
        code === "activity_not_live"
          ? nonLiveMessage
          : /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
            ? tReq(`syncErrorCode.${code}`)
            : tReq("syncErrorCode.generic");
      setLockNotice(msg);
      await refreshLocalState();
      return;
    }
    const refreshed = await localDb.lineups.get(record.key);
    if (refreshed) onSaved(refreshed);
    setNotice(t("saved"));
  };

  const confirmOverride = async () => {
    const p = pendingOverride;
    if (!p) return;
    setPendingOverride(null);
    await dismissRejectedMutation(p.rejectedMutationId).catch(() => {});
    await refreshLocalState();
    await save(true, { record: p.record, changed: p.changed, prevSaved: p.prevSaved });
  };

  const cancelOverride = async () => {
    const p = pendingOverride;
    if (!p) return;
    setPendingOverride(null);
    await dismissRejectedMutation(p.rejectedMutationId).catch(() => {});
    if (p.prevSaved) {
      await localDb.lineups.put(p.prevSaved).catch(() => {});
      onSaved(p.prevSaved);
    } else {
      await localDb.lineups.delete(p.record.key).catch(() => {});
      onSaved(undefined);
    }
    await refreshLocalState();
  };

  return (
    <section className="space-y-3 rounded-xl border border-border bg-card p-4">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="flex-1 text-lg font-bold">{reg.display_name}</h2>
        <span
          className={cn(
            "text-base font-semibold",
            limit && lineup.players.length === limit ? "text-emerald-700 dark:text-emerald-300" : "text-muted-foreground",
          )}
        >
          {limit ? t("countOf", { count: lineup.players.length, max: limit }) : t("count", { count: lineup.players.length })}
        </span>
      </div>
      {!editable && <p className="text-sm text-muted-foreground">{t("readOnly")}</p>}

      <p className="text-sm font-bold">{t("playing")}</p>
      {lineup.players.length === 0 && <p className="text-sm text-muted-foreground">{t("nonePicked")}</p>}
      <ol className="space-y-2">
        {lineup.players.map((id, i) => (
          <li key={id} className="flex min-h-14 flex-wrap items-center gap-2 rounded-lg border border-primary/40 bg-primary/5 p-2">
            <span className="w-7 text-center text-base font-bold tabular-nums">{i + 1}</span>
            <span className="min-w-0 flex-1 basis-40 truncate text-base font-semibold">{nameOf(id)}</span>
            {editable ? (
              <>
                <Mark
                  on={lineup.captain === id}
                  label={roleLabel(roles, "captain", locale)}
                  short={t("captainShort")}
                  onClick={() => setLineup((l) => setMark(l, "captain", id))}
                />
                <Mark
                  on={lineup.keeper === id}
                  label={roleLabel(roles, "keeper", locale)}
                  short={t("keeperShort")}
                  onClick={() => setLineup((l) => setMark(l, "keeper", id))}
                />
                <IconBtn label={t("up")} disabled={i === 0} onClick={() => setLineup((l) => movePlayer(l, id, -1))}>
                  <ArrowUp className="h-4 w-4" />
                </IconBtn>
                <IconBtn
                  label={t("down")}
                  disabled={i === lineup.players.length - 1}
                  onClick={() => setLineup((l) => movePlayer(l, id, 1))}
                >
                  <ArrowDown className="h-4 w-4" />
                </IconBtn>
                <IconBtn label={t("toBench")} onClick={() => setLineup((l) => togglePlayer(l, id, limit))}>
                  ✕
                </IconBtn>
              </>
            ) : (
              <span className="text-sm font-semibold text-muted-foreground">
                {[lineup.captain === id ? t("captainShort") : "", lineup.keeper === id ? t("keeperShort") : ""]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            )}
          </li>
        ))}
      </ol>

      {limit && lineup.players.length < limit ? (
        <p className="rounded-lg border border-amber-300 bg-amber-50/70 p-3 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
          {t("shortSide", { count: lineup.players.length, limit })}
        </p>
      ) : null}

      {editable && !organizer && !manager && (
        <p className="text-base text-muted-foreground">{t("addAsk")}</p>
      )}
      {editable && (organizer || manager) && (
        <div className="space-y-2 rounded-lg border border-dashed border-border p-3">
          <label className="block text-base font-semibold" htmlFor={`add-${side}`}>
            {t("addLabel")}
          </label>
          <div className="flex gap-2">
            <input
              id={`add-${side}`}
              className="min-h-12 min-w-0 flex-1 rounded-xl border border-border bg-card px-3 text-base"
              value={newName}
              maxLength={120}
              placeholder={t("addPlaceholder")}
              onChange={(e) => setNewName(e.target.value)}
            />
            <button type="button" className={btn} disabled={adding || !newName.trim()} onClick={() => void addPlayer()}>
              {t("add")}
            </button>
          </div>
          {addNote && <p className="text-base font-semibold" role="status">{addNote}</p>}
        </div>
      )}

      {bench.length > 0 && (
        <>
          <p className="pt-1 text-sm font-bold">{t("bench")}</p>
          <ul className="space-y-2">
            {bench.map((m) => {
              const full = Boolean(limit && lineup.players.length >= limit);
              return (
                <li key={m.member_id} className="flex min-h-14 items-center gap-2 rounded-lg border border-border p-2">
                  <span className="min-w-0 flex-1 truncate text-base">{m.display_name}</span>
                  {editable && (
                    <button
                      type="button"
                      className={btn}
                      disabled={full}
                      onClick={() => setLineup((l) => togglePlayer(l, String(m.member_id), limit))}
                    >
                      {full ? t("full") : t("pick")}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}

      {lockNotice && (
        <p
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-base font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <Lock className="h-4 w-4 shrink-0" />
          {lockNotice}
        </p>
      )}
      {notice && (
        <p role="status" className="flex items-center gap-2 text-sm font-semibold text-emerald-700 dark:text-emerald-300">
          {!isOnline && <CloudOff className="h-4 w-4" />}
          {notice}
        </p>
      )}
      {editable && (
        <button type="button" className={cn(primary, "w-full")} disabled={!dirty} onClick={() => void save(false)}>
          {t("save")}
        </button>
      )}
      {pendingOverride && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby={`override-lineup-title-${side}`}
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-border bg-card p-6 shadow-xl">
            <h2 id={`override-lineup-title-${side}`} className="text-xl font-extrabold text-foreground">
              {tLive("overrideConfirmTitle")}
            </h2>
            <p className="text-base text-muted-foreground">{tLive("overrideConfirmBody")}</p>
            <div className="flex flex-col gap-2 sm:flex-row-reverse">
              <button
                type="button"
                onClick={() => void confirmOverride()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground hover:opacity-95"
              >
                {tLive("overrideConfirmAction")}
              </button>
              <button
                type="button"
                onClick={() => void cancelOverride()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border bg-background px-4 text-base font-semibold hover:bg-muted"
              >
                {tLive("overrideCancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function Mark({ on, label, short, onClick }: { on: boolean; label: string; short: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={label}
      title={label}
      onClick={onClick}
      className={cn(
        "h-12 min-w-12 rounded-full border px-2 text-sm font-bold",
        on ? "border-primary bg-primary text-primary-foreground" : "border-border bg-background text-muted-foreground",
      )}
    >
      {short}
    </button>
  );
}

function IconBtn({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className="inline-flex h-12 w-12 items-center justify-center rounded-lg border border-border bg-background disabled:opacity-30"
    >
      {children}
    </button>
  );
}
