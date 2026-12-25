import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { MatchScorecard } from "@moc-community/api-client";

import { MatchScorerButton, StaffMatchButton } from "@/components/domain/control/staff-bar";
import { MatchDesk } from "@/components/domain/control/match-desk";
import { ShareButton } from "@/components/domain/ShareButton";
import { MatchAlertButton } from "@/components/domain/live/match-bell";
import { MatchLivePanel } from "@/components/domain/events/match-live-panel";
import { SetTable } from "@/components/domain/score-board";
import { BackLink } from "@/components/domain/way-back";
import { Link } from "@/i18n/routing";
import { tossFrom } from "@/lib/balls";
import { sideName } from "@/lib/draw";
import {
  EXTRAS,
  dismissal,
  economy,
  inningsFrom,
  strikeRate,
  type ExtraKey,
  type Innings,
  type Side,
} from "@/lib/innings";
import { pickField } from "@/lib/pick";
import { keepPolling } from "@/lib/events/live-score";
import { scoreView } from "@/lib/score-view";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export const revalidate = 30;

type Params = Promise<{ locale: string; slug: string; matchId: string }>;
type Payload = Record<string, unknown>;

function load(matchId: string) {
  return fetchPublicJson<MatchScorecard>(`/api/v1/matches/${encodeURIComponent(matchId)}/scorecard/`, 30);
}

/** "X won by 6 wickets" (the server's line) in the reader's language. */
async function resultLine(locale: string, data: MatchScorecard): Promise<string> {
  const t = await getTranslations({ locale, namespace: "scorecard.result" });
  const m = data.match;
  const p = (m.score_payload ?? {}) as Payload;
  if (p.no_result) return t("noResult");
  if (m.is_draw) return t("tie");
  if (Array.isArray(p.sets) && p.sets.length > 0 && m.status === "COMPLETED" && (m.winner_side === "A" || m.winner_side === "B")) {
    const won = [Number(p.sets_won_a) || 0, Number(p.sets_won_b) || 0];
    const [a, b] = m.winner_side === "A" ? won : [won[1], won[0]];
    const tr = await getTranslations({ locale, namespace: "rally" });
    return tr("wonSets", { side: sideName(m.winner_side === "A" ? m.side_a_name : m.side_b_name, locale), a, b });
  }
  const text = String(p.result_text ?? "");
  const by = /won by (\d+) (wicket|run)/.exec(text);
  if (by && (m.winner_side === "A" || m.winner_side === "B")) {
    const side = sideName(m.winner_side === "A" ? m.side_a_name : m.side_b_name, locale);
    return t(by[2] === "wicket" ? "byWickets" : "byRuns", { side, count: Number(by[1]) });
  }
  if (text && locale !== "hi") return text;
  if (m.status !== "COMPLETED" || (m.winner_side !== "A" && m.winner_side !== "B")) return "";
  const tf = await getTranslations({ locale, namespace: "findMatch" });
  return tf("won", { name: sideName(m.winner_side === "A" ? m.side_a_name : m.side_b_name, locale) });
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale, slug, matchId } = await params;
  const path = `/events/${slug}/matches/${matchId}`;
  const data = await load(matchId);
  if (!data) return buildPageMetadata({ locale, path, title: locale === "hi" ? "मैच" : "Match" });
  const m = data.match;
  const title = `${sideName(m.side_a_name, locale)} vs ${sideName(m.side_b_name, locale)}`;
  const summary = String((m.score_payload as Payload | undefined)?.summary ?? "");
  const line = await resultLine(locale, data);
  const event = locale === "hi" ? data.festival_title_hi || data.festival_title : data.festival_title || data.festival_title_hi;
  return buildPageMetadata({
    locale,
    path,
    title,
    description: [line, summary !== line ? summary : "", event].filter(Boolean).join(" · "),
  });
}

export default async function MatchScorecardPage({ params }: { params: Params }) {
  const { locale, slug, matchId } = await params;
  const t = await getTranslations({ locale, namespace: "scorecard" });
  const tp = await getTranslations({ locale, namespace: "scorecardPublic" });
  const data = await load(matchId);
  if (!data) {
    return (
      <p className="rounded-xl bg-secondary p-5 text-base">
        {tp("notFound")}
      </p>
    );
  }
  const m = data.match;
  const p = (m.score_payload ?? {}) as Payload;
  const players = data.players ?? {};
  const nameOf = (id: string) => players[id] ?? tp("unknown");
  const sideLabel = (s: Side) => sideName(s === "A" ? m.side_a_name : m.side_b_name, locale);
  const saved = Array.isArray(p.innings) ? (p.innings as Payload[]) : [];
  const innings = saved
    .map((raw) => {
      const side: Side = String(raw.side) === "B" ? "B" : "A";
      return inningsFrom(raw, side, []);
    });
  const score = scoreView(p);
  // Typed totals of a match that goes on stand in the live card, and only there.
  const cards = keepPolling(m.status, false) && !p.ball_setup ? innings.filter((i) => i.batting.length > 0 || i.bowling.length > 0) : innings;
  // The single balls and points are many, and the live card asks for its own.
  const slim = Object.fromEntries(Object.entries(p).filter(([key]) => key !== "balls" && key !== "points"));
  const tr = await getTranslations({ locale, namespace: "rally" });
  const line = await resultLine(locale, data);
  // A quick score fills the toss in by itself; ball by ball a Scorer recorded it.
  const toss = p.ball_setup ? tossFrom(p) : null;
  const potmId = String(p.player_of_the_match_member_id ?? "");
  const potm = potmId ? players[potmId] ?? (/^[0-9a-f-]{36}$/.test(potmId) ? "" : potmId) : "";
  const title = `${sideLabel("A")} vs ${sideLabel("B")}`;

  return (
    <div className="space-y-4 pb-8">
      <div className="flex flex-wrap items-center gap-x-5">
        {/* On a phone the arrow at the top does the same. */}
        <BackLink
          href={`/events/${slug}/schedule`}
          className="hidden min-h-12 items-center gap-2 rounded-[10px] border border-input bg-background px-4 font-bold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:inline-flex"
        >
          ← {tp("back")}
        </BackLink>
        <Link
          href={`/events/${slug}/activities/${m.module_slug ?? ""}`}
          className="inline-flex min-h-12 items-center text-base font-semibold text-muted-foreground underline underline-offset-4 hover:text-foreground"
        >
          {pickField(locale, m, "module_name")} · {pickField(locale, m, "category_name")}
        </Link>
      </div>
      <header className="space-y-2">
        <p className="text-base font-semibold text-primary">
          {pickField(locale, m, "round_label")}
          {m.court_or_table ? ` · ${m.court_or_table}` : ""}
        </p>
        <h1 className="font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]">{title}</h1>
        <ul className="space-y-1 text-base">
          {cards.map((inn) => (
            <li key={inn.side} className="flex justify-between gap-3">
              <span className={m.winner_side === inn.side ? "font-bold text-success dark:text-emerald-400" : ""}>
                {sideLabel(inn.side)}
              </span>
              <span className="font-bold tabular-nums">
                {inn.runs}/{inn.wickets} ({inn.overs})
              </span>
            </li>
          ))}
        </ul>
        {toss && (
          <p className="text-base text-muted-foreground">{tp(`toss.${toss.decision}`, { side: sideLabel(toss.winner) })}</p>
        )}
        {line && <p className="text-base font-semibold">{line}</p>}
        {!line && m.status === "IN_PROGRESS" && <p className="text-base text-muted-foreground">{tp("live")}</p>}
        {potm && <p className="text-base">{tp("potm", { name: potm })}</p>}
        {m.status === "SCHEDULED" && <MatchAlertButton slug={slug} matchId={m.id} />}
        <ShareButton title={title} text={[line, data.festival_title].filter(Boolean).join(" · ")} path={`/events/${slug}/matches/${m.id}`} />
        <MatchDesk slug={slug} festivalId={m.festival_id} />
        <StaffMatchButton slug={slug} matchId={m.id} status={m.status ?? ""} festivalId={m.festival_id} />
        {(m.side_a_registration_id || m.side_b_registration_id) && (
          <MatchScorerButton matchId={m.id} status={m.status ?? ""} festivalId={m.festival_id} />
        )}
      </header>

      {keepPolling(m.status, false) && (
        <MatchLivePanel matchId={m.id} status={m.status ?? ""} sideLabel={{ A: sideLabel("A"), B: sideLabel("B") }} payload={slim} />
      )}

      {/* While the match goes on, the live card above has the newest sets. */}
      {score?.kind === "sets" && !keepPolling(m.status, false) && (
        <section className="border-t border-border pt-4">
          <h2 className="font-heading text-lg font-bold">{tr("setScores")}</h2>
          <SetTable score={score} names={[sideLabel("A"), sideLabel("B")]} />
        </section>
      )}

      {innings.length === 0 && !score && !p.rally_setup && m.status !== "IN_PROGRESS" && !line && (
        <p className="rounded-xl bg-secondary p-5 text-base">{tp("notStarted")}</p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {cards.map((inn) => (
          <InningsCard key={inn.side} inn={inn} side={sideLabel(inn.side)} nameOf={nameOf} t={t} tp={tp} />
        ))}
      </div>
    </div>
  );
}

function InningsCard({
  inn,
  side,
  nameOf,
  t,
  tp,
}: {
  inn: Innings;
  side: string;
  nameOf: (id: string) => string;
  t: Awaited<ReturnType<typeof getTranslations>>;
  tp: Awaited<ReturnType<typeof getTranslations>>;
}) {
  const batted = inn.batting.filter((b) => b.how_out !== "did_not_bat" || b.balls > 0 || b.runs > 0);
  const dnb = inn.batting.filter((b) => !batted.includes(b));
  const extras = EXTRAS.reduce((s, k) => s + inn.extras[k], 0);
  const short: Record<ExtraKey, string> = { byes: "b", leg_byes: "lb", wides: "w", no_balls: "nb", penalties: "p" };
  return (
    <section className="space-y-3 border-t border-border pt-4">
      <h2 className="flex items-baseline justify-between gap-2 font-heading text-lg font-bold">
        <span>{t("inningsOf", { side })}</span>
        <span className="tabular-nums">
          {inn.runs}/{inn.wickets} <span className="text-base font-normal">({tp("oversN", { overs: inn.overs })})</span>
        </span>
      </h2>

      {batted.length > 0 && (
        <ol className="divide-y divide-border/70">
          {batted.map((b) => {
            const how = dismissal(b, nameOf);
            return (
              <li key={b.member_id} className="flex items-start justify-between gap-3 py-2">
                <div className="min-w-0">
                  <p className="text-base font-semibold">{nameOf(b.member_id)}</p>
                  <p className="text-base text-muted-foreground">{tp(`out.${how.key}`, how.values)}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-base font-bold tabular-nums">
                    {b.runs} <span className="text-base font-normal">({b.balls})</span>
                  </p>
                  <p className="text-base text-muted-foreground tabular-nums">
                    {tp("batFacts", { fours: b.fours, sixes: b.sixes, sr: strikeRate(b.runs, b.balls) })}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      )}
      {(extras > 0 || batted.length > 0) && (
        <p className="text-base">
          <span className="font-semibold">{t("extras")}</span> {extras}{" "}
          <span className="text-muted-foreground">
            ({EXTRAS.map((k) => `${short[k]} ${inn.extras[k]}`).join(", ")})
          </span>
        </p>
      )}
      {dnb.length > 0 && (
        <p className="text-base">
          <span className="font-semibold">{tp("didNotBat")}</span> {dnb.map((b) => nameOf(b.member_id)).join(", ")}
        </p>
      )}
      {inn.fall_of_wickets.length > 0 && (
        <p className="text-base">
          <span className="font-semibold">{tp("fall")}</span>{" "}
          {inn.fall_of_wickets
            .map((f, i) => `${f.score}-${i + 1}${f.batter_id ? ` (${nameOf(f.batter_id)}, ${f.over})` : ` (${f.over})`}`)
            .join(", ")}
        </p>
      )}

      {inn.bowling.length > 0 && (
        <div className="space-y-1 border-t border-border pt-3">
          <h3 className="text-base font-bold">{t("bowling")}</h3>
          <ol className="divide-y divide-border/70">
            {inn.bowling.map((b) => (
              <li key={b.member_id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0 text-base font-semibold">{nameOf(b.member_id)}</span>
                <span className="shrink-0 text-right">
                  <span className="block text-base font-bold tabular-nums">
                    {b.wickets}/{b.runs}
                  </span>
                  <span className="block text-base text-muted-foreground tabular-nums">
                    {tp("bowlFacts", { overs: b.overs, maidens: b.maidens, econ: economy(b.runs, b.overs) })}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </div>
      )}
      {inn.batting.length === 0 && inn.bowling.length === 0 && (
        <p className="text-base text-muted-foreground">{tp("totalsOnly")}</p>
      )}
    </section>
  );
}
