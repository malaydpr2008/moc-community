"use client";

import { ArrowDown, ArrowLeft, ArrowUp, CloudOff } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { btn, primary } from "@/components/domain/teams/team-bits";
import { useRouter } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { fetchMatchDetail } from "@/lib/events/api";
import { changedFields, movePlayer, setMark, startFromSquad, togglePlayer, type Lineup } from "@/lib/lineup";
import {
  localDb,
  type LocalLineupRecord,
  type LocalMatchRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import { enqueueLineupMutation, generateUuidV4, pullDeltaFromServer } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { roleLabel } from "@/lib/teams";
import { cn } from "@/lib/utils";

type Side = "A" | "B";

/** Spec 017 Part C: the playing XI of each side; works offline and syncs later. */
export default function LineupPage() {
  const t = useTranslations("teams.lineup");
  const locale = useLocale();
  const router = useRouter();
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const { session, isLoading } = useAuth();
  const [match, setMatch] = useState<LocalMatchRecord | null>(null);
  const [regs, setRegs] = useState<Record<Side, LocalRegistrationRecord | undefined>>({ A: undefined, B: undefined });
  const [lineups, setLineups] = useState<Record<Side, LocalLineupRecord | undefined>>({ A: undefined, B: undefined });
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    let m = await localDb.matches.get(matchId);
    if (!m && navigator.onLine) {
      await pullDeltaFromServer().catch(() => null);
      m = await localDb.matches.get(matchId);
      if (!m) {
        const res = await fetchMatchDetail(matchId);
        if (res.ok && res.data) m = res.data as unknown as LocalMatchRecord;
      }
    }
    setMatch(m ?? null);
    if (m) {
      const [a, b] = await Promise.all([
        m.side_a_registration_id ? localDb.registrations.get(m.side_a_registration_id) : undefined,
        m.side_b_registration_id ? localDb.registrations.get(m.side_b_registration_id) : undefined,
      ]);
      setRegs({ A: a, B: b });
      const rows = await localDb.lineups.where("match_id").equals(matchId).toArray();
      setLineups({ A: rows.find((r) => r.side === "A"), B: rows.find((r) => r.side === "B") });
    }
    setLoaded(true);
  }, [matchId]);

  useEffect(() => {
    if (!isLoading && session.authenticated && matchId) void load();
  }, [isLoading, session.authenticated, matchId, load]);

  const myTeams = useMemo(
    () =>
      new Set(
        (session.profile?.roles ?? [])
          .filter((r) => r.role === "TEAM_MANAGER" && r.scope_team_id)
          .map((r) => String(r.scope_team_id)),
      ),
    [session.profile],
  );

  if (isLoading || !session.authenticated || !loaded) return null;

  const canEdit = (side: Side) => {
    const reg = regs[side];
    if (!reg) return false;
    if (session.has_workspace_access) return true;
    return Boolean(reg.lasting_team_id && myTeams.has(reg.lasting_team_id) && match?.status !== "COMPLETED");
  };

  return (
    <div className="mx-auto max-w-2xl space-y-4 pb-8">
      <button
        type="button"
        onClick={() => router.back()}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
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
          {(["A", "B"] as const).map((side) =>
            regs[side]?.team_members?.length ? (
              <SideEditor
                key={side}
                match={match}
                side={side}
                reg={regs[side] as LocalRegistrationRecord}
                saved={lineups[side]}
                editable={canEdit(side)}
                onSaved={(rec) => setLineups((l) => ({ ...l, [side]: rec }))}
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
  onSaved,
}: {
  match: LocalMatchRecord;
  side: Side;
  reg: LocalRegistrationRecord;
  saved: LocalLineupRecord | undefined;
  editable: boolean;
  onSaved: (rec: LocalLineupRecord) => void;
}) {
  const t = useTranslations("teams.lineup");
  const locale = useLocale();
  const { isOnline, syncNow, refreshLocalState } = useSync();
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

  useEffect(() => {
    if (saved) setLineup({ players: saved.players, captain: saved.captain, keeper: saved.keeper });
  }, [saved]);

  const nameOf = (id: string) => squad.find((m) => m.member_id === id)?.display_name ?? "";
  const roles = reg.team_roles ?? [];
  const bench = squad.filter((m) => !lineup.players.includes(String(m.member_id)));
  const dirty = !saved || changedFields(saved, lineup).length > 0;

  const save = async () => {
    const base: Lineup = saved ?? { players: [], captain: "", keeper: "" };
    const changed = saved ? changedFields(base, lineup) : (["players", "captain", "keeper"] as const).slice();
    if (changed.length === 0) return;
    const record: LocalLineupRecord = {
      key: `${match.id}:${side}`,
      id: saved?.id ?? generateUuidV4(),
      match_id: match.id,
      side,
      ...lineup,
      version: saved?.version ?? 0,
    };
    await enqueueLineupMutation({
      record,
      changed: [...changed],
      summary: t("summary", { team: reg.display_name, count: lineup.players.length }),
    });
    onSaved(record);
    await refreshLocalState();
    if (isOnline) {
      await syncNow();
      setNotice(t("saved"));
    } else setNotice(t("savedOffline"));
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

      {notice && (
        <p role="status" className="flex items-center gap-2 text-sm font-semibold text-emerald-700 dark:text-emerald-300">
          {!isOnline && <CloudOff className="h-4 w-4" />}
          {notice}
        </p>
      )}
      {editable && (
        <button type="button" className={cn(primary, "w-full")} disabled={!dirty} onClick={() => void save()}>
          {t("save")}
        </button>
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
        "h-11 min-w-11 rounded-full border px-2 text-sm font-bold",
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
      className="inline-flex h-11 w-11 items-center justify-center rounded-lg border border-border bg-background disabled:opacity-30"
    >
      {children}
    </button>
  );
}
