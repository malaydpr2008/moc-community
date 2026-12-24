"use client";

import type { ChangedResult, ControlGame, LaterMatch } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, Choice, H2, Head, MAIN, SOFT, useNames } from "@/components/domain/control/bits";
import { FinishPanel, type Finished } from "@/components/domain/control/finish-panel";
import { BUTTON, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { placeOf, type ShownMatch } from "@/lib/control-matches";
import { changeResult, type LaterAnswer } from "@/lib/events/control-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** A site admin puts a result right, and sees first what this does to later matches (spec 063). */
export function ChangeView({
  slug,
  match,
  games,
  onBack,
  onSaved,
}: {
  slug: string;
  match: ShownMatch;
  games: readonly ControlGame[];
  onBack: () => void;
  onSaved: (text: string) => void;
}) {
  const t = useTranslations("control");
  const tChange = useTranslations("control.changeResult");
  const locale = useLocale();
  const names = useNames();
  const [result, setResult] = React.useState<Finished | null>(null);
  const [look, setLook] = React.useState<ChangedResult | null>(null);
  const [later, setLater] = React.useState<LaterAnswer | null>(null);
  const [why, setWhy] = React.useState("");
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  // The same change sent twice by a bad connection is saved once.
  const id = React.useRef("");
  const whyId = React.useId();
  const about = names.item(match, placeOf(match, { games: [...games] }));
  const side = (name: string) => names.side(name);
  const won = (r: Finished) => (r.winner ? t("won", { name: side(r.winner === "A" ? match.side_a : match.side_b) }) : t("level"));

  const send = async (next: Finished, answer: LaterAnswer | null, save: boolean) => {
    setBusy(true);
    setProblem(null);
    if (save && !id.current) id.current = crypto.randomUUID();
    const res = await orOffline(
      changeResult(slug, match.id, {
        winner: next.winner,
        ...(next.score ? { score: next.score } : {}),
        words: next.note ?? "",
        note: why.trim(),
        later: answer ?? "",
        save,
        ...(save ? { id: id.current, seen: look?.seen ?? "" } : {}),
      }),
    );
    setBusy(false);
    if (!res.ok || !res.data) {
      const code = String(res.errorBody?.code ?? "");
      setProblem(res.status === 0 ? "not_reached" : t.has(`refused.${code}`) ? code : "other");
      // Whoever changed it meanwhile was right or not: look again before anything is saved.
      if (code === "changed_since") {
        id.current = "";
        setLook(null);
        setResult(null);
        setLater(null);
      }
      return;
    }
    if (save) return onSaved(`${about}: ${won(next)}`);
    setResult(next);
    setLook(res.data);
    setLater(answer);
  };

  const again = () => {
    id.current = "";
    setLook(null);
    setResult(null);
    setLater(null);
    setProblem(null);
  };

  const line = (m: Pick<LaterMatch, "side_a" | "side_b">) => `${side(m.side_a)} – ${side(m.side_b)}`;
  const trouble = problem && (
    <p role="alert" className={PROBLEM}>
      {problem === "changed_since" ? tChange("changedSince") : t(`refused.${problem}`)}
    </p>
  );

  return (
    <div className="space-y-4">
      <Head title={tChange("title")} onBack={onBack} />
      <div className={CARD}>
        <p className="text-muted-foreground">{names.group(match)}</p>
        <p className="break-words font-heading text-2xl font-bold leading-8">{about}</p>
        <p className="break-words">
          {tChange("now", {
            result: [match.winner ? won({ winner: match.winner as "A" | "B" }) : match.level ? t("level") : t("noScoreYet"), match.score].filter(Boolean).join(", "),
          })}
        </p>
      </div>
      {trouble}
      {!result || !look ? (
        <div className={CARD} aria-busy={busy}>
          <h2 className={H2}>{tChange("right")}</h2>
          <FinishPanel
            item={match}
            game={games.find((g) => g.id === match.module_id)}
            leads
            adds
            onFinish={(next) => !busy && void send(next, null, false)}
            onLater={() => {}}
            onMissing={() => {}}
            onCancel={onBack}
          />
        </div>
      ) : (
        <>
          <div className={cn(SOFT, "space-y-1")}>
            <p className="text-muted-foreground">{tChange("willBe")}</p>
            <p className="break-words text-lg font-bold">{won(result)}</p>
          </div>

          {look.asks && (
            <section className="space-y-2">
              <h2 className={H2}>{tChange("begun")}</h2>
              <Choice
                label={tChange("begun")}
                columns={1}
                value={later}
                onPick={(v) => !busy && void send(result, v, false)}
                options={[
                  ...(look.may_rename || later === "NAME" ? [{ value: "NAME" as const, text: tChange("name"), sub: tChange("nameHint") }] : []),
                  { value: "AGAIN" as const, text: tChange("again"), sub: tChange("againHint") },
                ]}
              />
              {!look.may_rename && later !== "NAME" && <p className="text-muted-foreground">{tChange("cardHint")}</p>}
            </section>
          )}
          {later === "NAME" && (
            <button type="button" onClick={() => void send(result, "AGAIN", false)} className="min-h-12 text-left font-semibold text-primary underline underline-offset-4">
              {tChange("ratherAgain")}
            </button>
          )}

          {look.later.length > 0 && (!look.asks || later) && (
            <section className="space-y-2">
              <h2 className={H2}>{tChange("others")}</h2>
              <ul className="grid gap-2">
                {look.later.map((m) => (
                  <li key={m.id} className={cn(CARD, "space-y-1")}>
                    <span className="block text-muted-foreground">{pickField(locale, m, "round_label")}</span>
                    <span className="block break-words text-muted-foreground line-through">{line(m)}</span>
                    <strong className="block break-words text-[17px]">{line(m.after)}</strong>
                    {m.again && <span className="block font-semibold text-amber-800 dark:text-amber-300">{tChange("resultGone")}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {look.later.length === 0 && <p>{tChange("noOthers")}</p>}

          <label htmlFor={whyId} className="block space-y-1.5">
            <span className="block font-semibold">{tChange("why")}</span>
            <input id={whyId} value={why} maxLength={120} onChange={(e) => setWhy(e.target.value)} className={cn(INPUT, "min-h-12")} />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" disabled={busy || (look.asks && !later)} onClick={() => void send(result, later, true)} className={cn(BUTTON, MAIN, "px-2 leading-5")}>
              {tChange("save")}
            </button>
            <button type="button" disabled={busy} onClick={again} className={cn(BUTTON, LINE, "px-2 leading-5")}>
              {tChange("back")}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
