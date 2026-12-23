"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import { Choice, H2, Head } from "@/components/domain/control/bits";
import { BUTTON, DARK, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import type { ShownBoard } from "@/lib/control";
import { setControlLimits } from "@/lib/events/control-api";
import { cn } from "@/lib/utils";

const LATE = [3, 5, 10, 15] as const;
const LONG = [25, 33, 50, 100] as const;

/** Spec 046 FR-008: the organizer decides when Control calls something late or too long. */
export function LimitsView({ slug, board, onBack, onSaved }: { slug: string; board: ShownBoard; onBack: () => void; onSaved: () => void }) {
  const t = useTranslations("control");
  const [late, setLate] = React.useState<number>(board.limits?.late_minutes ?? 5);
  const [long, setLong] = React.useState<number>(board.limits?.long_percent ?? 33);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<"offlineLimits" | "callFailed" | null>(null);
  const save = async () => {
    setBusy(true);
    const res = await orOffline(setControlLimits(slug, { late_minutes: late, long_percent: long }));
    setBusy(false);
    if (res.ok) onSaved();
    else setProblem(res.status === 0 ? "offlineLimits" : "callFailed");
  };
  return (
    <div className="space-y-5">
      <Head title={t("limits")} onBack={onBack} />
      <section className="space-y-2">
        <h2 className={H2}>{t("lateAfter")}</h2>
        <Choice label={t("lateAfter")} columns={2} value={late} onPick={setLate} options={LATE.map((n) => ({ value: n, text: t("min", { n }) }))} />
      </section>
      <section className="space-y-2">
        <h2 className={H2}>{t("longAfter")}</h2>
        <Choice
          label={t("longAfter")}
          columns={1}
          value={long}
          onPick={setLong}
          options={LONG.map((n) => ({
            value: n,
            text: t(`longer.${n}`),
            sub: t("longExample", { usual: 30, n: Math.ceil((30 * (100 + n)) / 100) }),
          }))}
        />
      </section>
      <p className="text-muted-foreground">{t("limitsHint")}</p>
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`help.${problem}`)}
        </p>
      )}
      <button type="button" disabled={busy} onClick={() => void save()} className={cn(BUTTON, DARK, "w-full")}>
        {t("saveLimits")}
      </button>
    </div>
  );
}
