"use client";

import { ArrowLeft, ChevronDown, ChevronUp, CloudOff, Plus, Trash2 } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import { btn, input, primary } from "@/components/domain/teams/team-bits";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { fetchMatchDetail, releaseMatchScoring, takeMatchScoring } from "@/lib/events/api";
import {
  BOWLER_WICKETS,
  EXTRAS,
  HOW_OUT,
  NEEDS_FIELDER,
  bowlRow,
  cardRuns,
  cardWickets,
  checkInnings,
  deriveResult,
  hasCard,
  inningsFrom,
  inningsPayload,
  num,
  oversText,
  bowledBalls,
  totals,
  type BatRow,
  type BowlRow,
  type HowOut,
  type Innings,
  type Problem,
  type Side,
} from "@/lib/innings";
import {
  localDb,
  type LocalLineupRecord,
  type LocalMatchRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import { enqueueMatchMutation, pullDeltaFromServer } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const other = (s: Side): Side => (s === "A" ? "B" : "A");
type Hold = { state: "checking" | "mine" | "offline" } | { state: "other"; holder: string; since: string };

/** Spec 018 Part A: the full scorecard of a match with innings, phone first; works offline. */
export default function ScorecardPage() {
  const t = useTranslations("scorecard");
  const locale = useLocale();
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const { session, isLoading } = useAuth();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [match, setMatch] = useState<LocalMatchRecord | null>(null);
  const [regs, setRegs] = useState<Record<Side, LocalRegistrationRecord | undefined>>({ A: undefined, B: undefined });
  const [lineups, setLineups] = useState<Record<Side, LocalLineupRecord | undefined>>({ A: undefined, B: undefined });
  const [loaded, setLoaded] = useState(false);
  const [cards, setCards] = useState<Record<Side, Innings> | null>(null);
  const [first, setFirst] = useState<Side>("A");
  const [tab, setTab] = useState(0);
  const [reduced, setReduced] = useState("");
  const [target, setTarget] = useState("");
  const [noResult, setNoResult] = useState(false);
  const [finished, setFinished] = useState(false);
  const [hold, setHold] = useState<Hold>({ state: "checking" });
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const load = useCallback(async () => {
    let m = await localDb.matches.get(matchId);
    if (navigator.onLine) {
      if (!m) await pullDeltaFromServer().catch(() => null);
      const pending = await localDb.sync_outbox
        .where("entity_id")
        .equals(matchId)
        .filter((i) => i.status !== "REJECTED")
        .count();
      if (pending === 0) {
        const res = await fetchMatchDetail(matchId);
        if (res.ok && res.data) m = res.data as unknown as LocalMatchRecord;
      }
      m = m ?? (await localDb.matches.get(matchId));
    }
    setMatch(m ?? null);
    if (m) {
      const [a, b] = await Promise.all([
        m.side_a_registration_id ? localDb.registrations.get(m.side_a_registration_id) : undefined,
        m.side_b_registration_id ? localDb.registrations.get(m.side_b_registration_id) : undefined,
      ]);
      setRegs({ A: a, B: b });
      const rows = await localDb.lineups.where("match_id").equals(matchId).toArray();
      const lu = { A: rows.find((r) => r.side === "A"), B: rows.find((r) => r.side === "B") };
      setLineups(lu);
      const p = (m.score_payload ?? {}) as Record<string, unknown>;
      const saved = Array.isArray(p.innings) ? (p.innings as Record<string, unknown>[]) : [];
      const bySide = (s: Side) => saved.find((i) => String(i.side) === s);
      setCards({
        A: inningsFrom(bySide("A"), "A", lu.A?.players ?? []),
        B: inningsFrom(bySide("B"), "B", lu.B?.players ?? []),
      });
      setFirst(saved[0]?.side === "B" ? "B" : "A");
      setReduced(p.reduced_overs ? String(p.reduced_overs) : "");
      setTarget(p.target ? String(p.target) : "");
      setNoResult(Boolean(p.no_result));
      setFinished(m.status === "COMPLETED");
    }
    setLoaded(true);
  }, [matchId]);

  useEffect(() => {
    if (!isLoading && session.authenticated && matchId) void load();
  }, [isLoading, session.authenticated, matchId, load]);

  // FR-006: hold the scorecard while it is open; let it go on leaving.
  const take = useCallback(
    async (takeOver: boolean) => {
      if (!navigator.onLine) return setHold({ state: "offline" });
      const res = await takeMatchScoring(matchId, takeOver);
      if (!res.ok || !res.data) return setHold({ state: "offline" });
      setHold(res.data.ok ? { state: "mine" } : { state: "other", holder: res.data.holder_name, since: res.data.since });
    },
    [matchId],
  );
  const haveMatch = match !== null;
  useEffect(() => {
    if (!haveMatch) return;
    void take(false);
    return () => {
      if (navigator.onLine) void releaseMatchScoring(matchId);
    };
  }, [haveMatch, matchId, take]);

  const names = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of ["A", "B"] as Side[]) {
      for (const m of regs[s]?.team_members ?? []) if (m.member_id) map.set(m.member_id, m.display_name);
    }
    return map;
  }, [regs]);
  const nameOf = (id: string) => names.get(id) ?? t("unknownPlayer");

  if (isLoading || !session.authenticated || !loaded) return null;
  if (!match || !cards) return <p className="rounded-xl border border-border bg-card p-5 text-base">{t("notFound")}</p>;

  const config = (match.module_template_config ?? {}) as Record<string, unknown>;
  const overLimit = num(reduced) || num(config.overs_per_side) || 10;
  const players = num(config.players_per_team) || 11;
  const allOut = {
    A: Math.max(1, (lineups.A?.players.length || players) - 1),
    B: Math.max(1, (lineups.B?.players.length || players) - 1),
  };
  const sideLabel = (s: Side) => sideName(s === "A" ? match.side_a_name : match.side_b_name, locale);
  const order: Side[] = [first, other(first)];
  const used = (inn: Innings) =>
    inn.runs.trim() !== "" || inn.batting.some((b) => b.how_out !== "did_not_bat") || hasCard({ ...inn, batting: [] });
  const playing = order.filter((s) => used(cards[s]));
  const problems: Problem[] = playing.flatMap((s) =>
    checkInnings(cards[s], { overLimit, battingSide: lineups[s]?.players, fieldingSide: lineups[other(s)]?.players }),
  );
  const result = deriveResult(
    playing.map((s) => ({ side: s, ...totals(cards[s]) })),
    { allOut, target: num(target) || null, noResult, completed: finished },
  );
  const noLineup = !lineups.A?.players.length || !lineups.B?.players.length;

  const update = (s: Side, fn: (inn: Innings) => Innings) => setCards((c) => (c ? { ...c, [s]: fn(c[s]) } : c));

  const resultText = () => {
    switch (result.kind) {
      case "no_result":
        return t("result.noResult");
      case "tie":
        return t("result.tie");
      case "wickets":
        return t("result.byWickets", { side: sideLabel(result.winner), count: result.by });
      case "runs":
        return t("result.byRuns", { side: sideLabel(result.winner), count: result.by });
      default:
        return t("result.none");
    }
  };

  const save = async () => {
    setSaving(true);
    setToast(null);
    try {
      const base = (match.score_payload ?? {}) as Record<string, unknown>;
      const score_payload = {
        ...base,
        mode: "FULL",
        innings: playing.map((s) => inningsPayload(cards[s])),
        reduced_overs: num(reduced) || null,
        target: num(target) || null,
        no_result: noResult,
        result_text: "",
      };
      const winner = result.kind === "wickets" || result.kind === "runs" ? result.winner : "";
      const payload = {
        score_payload,
        status: finished ? "COMPLETED" : "IN_PROGRESS",
        winner_side: winner,
        is_draw: result.kind === "tie",
        notes: match.notes ?? "",
      };
      const updated = { ...match, ...payload } as LocalMatchRecord;
      await enqueueMatchMutation({
        entityId: match.id,
        baseVersion: match.version ?? 1,
        payload,
        localRecord: updated,
        summary: `${match.module_name || "Match"}: ${match.side_a_name} vs ${match.side_b_name} (${t("title")})`,
      });
      setMatch(updated);
      await refreshLocalState();
      if (isOnline) {
        await syncNow();
        const fresh = await localDb.matches.get(match.id);
        if (fresh) setMatch(fresh);
        setToast(t("saved"));
      } else {
        setToast(t("savedOffline"));
      }
    } finally {
      setSaving(false);
    }
  };

  const side = order[tab];
  const inn = cards[side];
  const fielders = lineups[other(side)]?.players ?? [];

  return (
    <div className="mx-auto max-w-2xl space-y-4 pb-8">
      <Link
        href={`/work/score/${match.id}`}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </Link>
      <div>
        <p className="text-sm font-semibold text-primary">
          {pickField(locale, match, "module_name")} · {pickField(locale, match, "category_name")} ·{" "}
          {pickField(locale, match, "round_label")}
        </p>
        <h1 className="font-heading text-2xl font-bold">
          {sideLabel("A")} vs {sideLabel("B")}
        </h1>
        <p className="text-base text-muted-foreground">{t("hint")}</p>
      </div>

      {hold.state === "other" && (
        <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base dark:border-amber-800 dark:bg-amber-950/40">
          <p>{t("heldBy", { name: hold.holder, time: new Date(hold.since).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" }) })}</p>
          <button type="button" className={btn} onClick={() => void take(true)}>
            {t("takeOver")}
          </button>
        </div>
      )}
      {hold.state === "offline" && (
        <p className="flex items-center gap-2 rounded-lg bg-muted px-3 py-2 text-sm">
          <CloudOff className="h-4 w-4" />
          {t("offline")}
        </p>
      )}
      {noLineup && (
        <div className="space-y-2 rounded-xl border border-border bg-card p-4">
          <p className="text-base">{t("needLineup")}</p>
          <Link href={`/work/lineup/${match.id}`} className={btn}>
            {t("openLineup")}
          </Link>
        </div>
      )}

      <section className="space-y-3 rounded-xl border border-border bg-card p-4">
        <p className="text-sm font-semibold">{t("battingFirst")}</p>
        <div className="grid grid-cols-2 gap-2">
          {(["A", "B"] as Side[]).map((s) => (
            <button
              key={s}
              type="button"
              aria-pressed={first === s}
              className={cn(btn, first === s && "border-primary bg-primary/10 text-primary")}
              onClick={() => setFirst(s)}
            >
              {sideLabel(s)}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <NumberField label={t("reducedOvers")} value={reduced} placeholder={String(num(config.overs_per_side) || 10)} onChange={setReduced} />
          <NumberField label={t("target")} value={target} placeholder={t("targetAuto")} onChange={setTarget} />
        </div>
        <Check label={t("noResult")} checked={noResult} onChange={setNoResult} />
        <Check label={t("finished")} checked={finished} onChange={setFinished} />
      </section>

      <div role="tablist" className="grid grid-cols-2 gap-2">
        {order.map((s, i) => {
          const tt = totals(cards[s]);
          return (
            <button
              key={s}
              role="tab"
              type="button"
              aria-selected={tab === i}
              className={cn(btn, "flex-col py-2", tab === i && "border-primary bg-primary/10 text-primary")}
              onClick={() => setTab(i)}
            >
              <span>{t("inningsOf", { side: sideLabel(s) })}</span>
              <span className="text-xs font-normal">
                {tt.runs}/{tt.wickets} ({tt.overs})
              </span>
            </button>
          );
        })}
      </div>

      <section className="space-y-2">
        <h2 className="font-heading text-lg font-bold">{t("batting")}</h2>
        {inn.batting.length === 0 && <p className="text-base text-muted-foreground">{t("noBatters")}</p>}
        {inn.batting.map((b, i) => (
          <BatterCard
            key={b.member_id}
            row={b}
            name={nameOf(b.member_id)}
            fielders={fielders}
            nameOf={nameOf}
            onChange={(row) => update(side, (x) => ({ ...x, batting: x.batting.map((r, j) => (j === i ? row : r)) }))}
          />
        ))}
      </section>

      <BowlingSection
        inn={inn}
        fielders={fielders}
        nameOf={nameOf}
        onChange={(bowling) => update(side, (x) => ({ ...x, bowling }))}
      />

      <section className="space-y-2 rounded-xl border border-border bg-card p-4">
        <h2 className="font-heading text-lg font-bold">{t("extras")}</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {EXTRAS.map((k) => (
            <NumberField
              key={k}
              label={t(`extra.${k}`)}
              value={inn.extras[k] ? String(inn.extras[k]) : ""}
              onChange={(v) => update(side, (x) => ({ ...x, extras: { ...x.extras, [k]: num(v) } }))}
            />
          ))}
        </div>
      </section>

      <section className="space-y-2 rounded-xl border border-border bg-card p-4">
        <h2 className="font-heading text-lg font-bold">{t("totals")}</h2>
        <p className="text-sm text-muted-foreground">{t("totalsHint")}</p>
        <div className="grid grid-cols-3 gap-3">
          <NumberField label={t("runs")} value={inn.runs} placeholder={String(cardRuns(inn))} onChange={(v) => update(side, (x) => ({ ...x, runs: v }))} />
          <NumberField label={t("wickets")} value={inn.wickets} placeholder={String(cardWickets(inn))} onChange={(v) => update(side, (x) => ({ ...x, wickets: v }))} />
          <TextField label={t("overs")} value={inn.overs} placeholder={oversText(bowledBalls(inn))} onChange={(v) => update(side, (x) => ({ ...x, overs: v }))} />
        </div>
      </section>

      <FallSection inn={inn} nameOf={nameOf} onChange={(fall_of_wickets) => update(side, (x) => ({ ...x, fall_of_wickets }))} />

      <section className="space-y-2 rounded-xl border border-border bg-card p-4">
        <h2 className="font-heading text-lg font-bold">{t("resultTitle")}</h2>
        <p className="text-base font-semibold">{resultText()}</p>
        {problems.length > 0 && (
          <ul className="space-y-1 rounded-lg border border-red-300 bg-red-50 p-3 text-base text-red-900 dark:border-red-800 dark:bg-red-950/40 dark:text-red-200">
            {problems.map((p, i) => (
              <li key={i}>{problemText(t, p, sideLabel, nameOf)}</li>
            ))}
          </ul>
        )}
      </section>

      {match.festival_slug && (
        <Link href={`/events/${match.festival_slug}/matches/${match.id}`} className={btn}>
          {t("viewPublic")}
        </Link>
      )}

      {toast && (
        <p className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-base font-semibold text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
          {toast}
        </p>
      )}

      <div className="sticky bottom-16 z-10 rounded-xl border border-border bg-card/95 p-3 backdrop-blur lg:bottom-2">
        <div className="flex gap-2">
          <button
            type="button"
            className={cn(primary, "flex-1")}
            disabled={saving || problems.length > 0 || hold.state === "other" || playing.length === 0}
            onClick={() => void save()}
          >
            {saving ? t("saving") : problems.length > 0 ? t("fixFirst", { count: problems.length }) : t("save")}
          </button>
        </div>
      </div>
    </div>
  );
}

function problemText(
  t: ReturnType<typeof useTranslations>,
  p: Problem,
  sideLabel: (s: Side) => string,
  nameOf: (id: string) => string,
): string {
  const side = sideLabel(p.side);
  switch (p.code) {
    case "total_mismatch":
      return t("problem.total_mismatch", { side, card: p.card, total: p.total });
    case "wickets_mismatch":
      return t("problem.wickets_mismatch", { side, out: p.out, total: p.total });
    case "bowler_wickets":
      return t("problem.bowler_wickets", { side, bowlers: p.bowlers, allowed: p.allowed });
    case "overs_limit":
      return t("problem.overs_limit", { side, overs: p.overs, limit: p.limit });
    case "bowling_overs":
      return t("problem.bowling_overs", { side, bowled: p.bowled, overs: p.overs });
    case "twice":
      return t("problem.twice", { side, name: nameOf(p.member_id) });
    case "not_in_lineup":
      return t("problem.not_in_lineup", { side, name: nameOf(p.member_id) });
    case "no_lineup":
      return t("problem.no_lineup", { side });
    default:
      return t("problem.bad_overs", { side });
  }
}

function NumberField(props: { label: string; value: string; placeholder?: string; onChange: (v: string) => void }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold">{props.label}</span>
      <input
        className={input}
        inputMode="numeric"
        pattern="[0-9]*"
        value={props.value}
        placeholder={props.placeholder}
        onChange={(e) => props.onChange(e.target.value.replace(/[^0-9]/g, ""))}
      />
    </label>
  );
}

function TextField(props: { label: string; value: string; placeholder?: string; onChange: (v: string) => void }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold">{props.label}</span>
      <input
        className={input}
        inputMode="decimal"
        value={props.value}
        placeholder={props.placeholder}
        onChange={(e) => props.onChange(e.target.value.replace(/[^0-9.]/g, ""))}
      />
    </label>
  );
}

function Check(props: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex min-h-12 items-center gap-3 text-base">
      <input type="checkbox" className="h-6 w-6" checked={props.checked} onChange={(e) => props.onChange(e.target.checked)} />
      {props.label}
    </label>
  );
}

function PlayerSelect(props: { label: string; value: string; ids: string[]; nameOf: (id: string) => string; onChange: (v: string) => void }) {
  const t = useTranslations("scorecard");
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold">{props.label}</span>
      <select className={input} value={props.value} onChange={(e) => props.onChange(e.target.value)}>
        <option value="">{t("choose")}</option>
        {props.ids.map((id) => (
          <option key={id} value={id}>
            {props.nameOf(id)}
          </option>
        ))}
      </select>
    </label>
  );
}

function BatterCard(props: {
  row: BatRow;
  name: string;
  fielders: string[];
  nameOf: (id: string) => string;
  onChange: (row: BatRow) => void;
}) {
  const t = useTranslations("scorecard");
  const [open, setOpen] = useState(false);
  const b = props.row;
  const set = (patch: Partial<BatRow>) => props.onChange({ ...b, ...patch });
  const batted = b.how_out !== "did_not_bat";
  return (
    <div className="rounded-xl border border-border bg-card">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-2 text-left"
      >
        <span>
          <span className="block text-base font-semibold">{props.name}</span>
          <span className="block text-sm text-muted-foreground">
            {t(`howOut.${b.how_out}`)}
            {b.bowler_id && BOWLER_WICKETS.includes(b.how_out) ? ` · ${t("bowlerShort", { name: props.nameOf(b.bowler_id) })}` : ""}
          </span>
        </span>
        <span className="flex items-center gap-2 text-base font-bold">
          {batted ? `${b.runs} (${b.balls})` : ""}
          {open ? <ChevronUp className="h-5 w-5" /> : <ChevronDown className="h-5 w-5" />}
        </span>
      </button>
      {open && (
        <div className="space-y-3 border-t border-border p-4">
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{t("howOutLabel")}</span>
            <select className={input} value={b.how_out} onChange={(e) => set({ how_out: e.target.value as HowOut })}>
              {HOW_OUT.map((h) => (
                <option key={h} value={h}>
                  {t(`howOut.${h}`)}
                </option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <NumberField label={t("runs")} value={b.runs ? String(b.runs) : ""} onChange={(v) => set({ runs: num(v), how_out: batted ? b.how_out : "not_out" })} />
            <NumberField label={t("balls")} value={b.balls ? String(b.balls) : ""} onChange={(v) => set({ balls: num(v), how_out: batted ? b.how_out : "not_out" })} />
            <NumberField label={t("fours")} value={b.fours ? String(b.fours) : ""} onChange={(v) => set({ fours: num(v) })} />
            <NumberField label={t("sixes")} value={b.sixes ? String(b.sixes) : ""} onChange={(v) => set({ sixes: num(v) })} />
          </div>
          {BOWLER_WICKETS.includes(b.how_out) && (
            <PlayerSelect label={t("bowler")} value={b.bowler_id} ids={props.fielders} nameOf={props.nameOf} onChange={(v) => set({ bowler_id: v })} />
          )}
          {NEEDS_FIELDER.includes(b.how_out) && (
            <PlayerSelect label={t("fielder")} value={b.fielder_id} ids={props.fielders} nameOf={props.nameOf} onChange={(v) => set({ fielder_id: v })} />
          )}
        </div>
      )}
    </div>
  );
}

function BowlingSection(props: { inn: Innings; fielders: string[]; nameOf: (id: string) => string; onChange: (rows: BowlRow[]) => void }) {
  const t = useTranslations("scorecard");
  const [removed, setRemoved] = useState<{ row: BowlRow; at: number } | null>(null);
  const rows = props.inn.bowling;
  const free = props.fielders.filter((id) => !rows.some((r) => r.member_id === id));
  const set = (i: number, patch: Partial<BowlRow>) => props.onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <section className="space-y-2 rounded-xl border border-border bg-card p-4">
      <h2 className="font-heading text-lg font-bold">{t("bowling")}</h2>
      {rows.map((r, i) => (
        <div key={r.member_id} className="space-y-3 rounded-lg border border-border p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-base font-semibold">{props.nameOf(r.member_id)}</span>
            <button
              type="button"
              aria-label={t("removeBowler", { name: props.nameOf(r.member_id) })}
              className={btn}
              onClick={() => {
                setRemoved({ row: r, at: i });
                props.onChange(rows.filter((_, j) => j !== i));
              }}
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <TextField label={t("overs")} value={r.overs} onChange={(v) => set(i, { overs: v })} />
            <NumberField label={t("maidens")} value={r.maidens ? String(r.maidens) : ""} onChange={(v) => set(i, { maidens: num(v) })} />
            <NumberField label={t("runs")} value={r.runs ? String(r.runs) : ""} onChange={(v) => set(i, { runs: num(v) })} />
            <NumberField label={t("wickets")} value={r.wickets ? String(r.wickets) : ""} onChange={(v) => set(i, { wickets: num(v) })} />
            <NumberField label={t("extra.wides")} value={r.wides ? String(r.wides) : ""} onChange={(v) => set(i, { wides: num(v) })} />
            <NumberField label={t("extra.no_balls")} value={r.no_balls ? String(r.no_balls) : ""} onChange={(v) => set(i, { no_balls: num(v) })} />
          </div>
        </div>
      ))}
      {removed && (
        <p className="flex items-center justify-between gap-2 rounded-lg bg-muted px-3 py-2 text-base">
          {t("bowlerRemoved", { name: props.nameOf(removed.row.member_id) })}
          <button
            type="button"
            className={btn}
            onClick={() => {
              const next = [...rows];
              next.splice(removed.at, 0, removed.row);
              props.onChange(next);
              setRemoved(null);
            }}
          >
            {t("undo")}
          </button>
        </p>
      )}
      {free.length > 0 && (
        <label className="block space-y-1">
          <span className="flex items-center gap-1 text-sm font-semibold">
            <Plus className="h-4 w-4" />
            {t("addBowler")}
          </span>
          <select
            className={input}
            value=""
            onChange={(e) => {
              if (!e.target.value) return;
              setRemoved(null);
              props.onChange([...rows, bowlRow(e.target.value)]);
            }}
          >
            <option value="">{t("choose")}</option>
            {free.map((id) => (
              <option key={id} value={id}>
                {props.nameOf(id)}
              </option>
            ))}
          </select>
        </label>
      )}
    </section>
  );
}

function FallSection(props: { inn: Innings; nameOf: (id: string) => string; onChange: (rows: Innings["fall_of_wickets"]) => void }) {
  const t = useTranslations("scorecard");
  const rows = props.inn.fall_of_wickets;
  const outIds = props.inn.batting.filter((b) => b.how_out !== "not_out" && b.how_out !== "did_not_bat").map((b) => b.member_id);
  const set = (i: number, patch: Partial<Innings["fall_of_wickets"][number]>) =>
    props.onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <details className="rounded-xl border border-border bg-card p-4">
      <summary className="min-h-12 cursor-pointer content-center font-heading text-lg font-bold">{t("fallOfWickets")}</summary>
      <div className="mt-2 space-y-3">
        {rows.map((r, i) => (
          <div key={i} className="grid grid-cols-[1fr_1fr_auto] items-end gap-2">
            <NumberField label={t("fallScore", { n: i + 1 })} value={r.score ? String(r.score) : ""} onChange={(v) => set(i, { score: num(v) })} />
            <TextField label={t("overs")} value={r.over} onChange={(v) => set(i, { over: v })} />
            <button type="button" aria-label={t("removeFall")} className={btn} onClick={() => props.onChange(rows.filter((_, j) => j !== i))}>
              <Trash2 className="h-4 w-4" />
            </button>
            <div className="col-span-3">
              <PlayerSelect label={t("fallBatter")} value={r.batter_id} ids={outIds} nameOf={props.nameOf} onChange={(v) => set(i, { batter_id: v })} />
            </div>
          </div>
        ))}
        {rows.length < 10 && (
          <button type="button" className={btn} onClick={() => props.onChange([...rows, { score: 0, over: "0.0", batter_id: "" }])}>
            <Plus className="h-4 w-4" />
            {t("addFall")}
          </button>
        )}
      </div>
    </details>
  );
}
