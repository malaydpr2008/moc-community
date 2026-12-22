"use client";

import { Users } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { orOffline } from "@/lib/connection";
import { buildTeam } from "@/lib/events/invoice-api";
import { cn } from "@/lib/utils";

interface EntryLike {
  id: string;
  display_name?: string;
  village_unit?: string | null;
  member_id?: string | null;
}

const INPUT = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";

/** Spec 032 FR-014: staff turn "find me a team" players into a team, or add them to one. */
export function TeamBuilder({
  categoryId,
  singles,
  teams,
  onDone,
}: {
  categoryId: string;
  singles: EntryLike[];
  teams: EntryLike[];
  onDone: (message: string) => Promise<void>;
}) {
  const t = useTranslations("teamBuilder");
  const [ids, setIds] = useState<string[]>([]);
  const [teamId, setTeamId] = useState("");
  const [name, setName] = useState("");
  const [captain, setCaptain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const chosen = singles.filter((s) => ids.includes(s.id));

  const save = async () => {
    if (!teamId && !name.trim()) {
      setError(t("error.team_name_required"));
      return;
    }
    setBusy(true);
    setError(null);
    const res = await orOffline(
      buildTeam(categoryId, {
        registration_ids: chosen.map((c) => c.id),
        team_name: teamId ? "" : name.trim(),
        team_registration_id: teamId || null,
        captain_member_id: teamId ? null : captain || chosen[0]?.member_id || null,
      }),
    );
    setBusy(false);
    if (res.ok) {
      setIds([]);
      setName("");
      setCaptain("");
      setTeamId("");
      await onDone(t("done"));
      return;
    }
    const code = String(res.errorBody?.code ?? res.error ?? "");
    if (code === "offline") setError(t("offline"));
    else if (code === "team_too_big") {
      setError(t("error.team_too_big", { limit: Number(res.errorBody?.limit ?? 0) }));
    } else if (code === "unpaired_entry_not_found") {
      setIds([]);
      await onDone(t("error.unpaired_entry_not_found"));
    } else setError(t("error.failed"));
  };

  return (
    <section className="space-y-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 dark:bg-amber-950/30">
      <div>
        <h3 className="text-base font-bold">{t("title", { count: singles.length })}</h3>
        <p className="text-base">{t("hint")}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {singles.map((s) => {
          const active = ids.includes(s.id);
          return (
            <button
              key={s.id}
              type="button"
              aria-pressed={active}
              onClick={() =>
                setIds((prev) => (active ? prev.filter((x) => x !== s.id) : [...prev, s.id]))
              }
              className={cn(
                "min-h-12 rounded-full border px-4 text-base font-medium",
                active ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card",
              )}
            >
              {s.display_name}
              {s.village_unit ? ` (${s.village_unit})` : ""}
            </button>
          );
        })}
      </div>

      {chosen.length > 0 && (
        <div className="space-y-3">
          {teams.length > 0 && (
            <label className="block space-y-1">
              <span className="text-base font-medium">{t("into")}</span>
              <select value={teamId} onChange={(e) => setTeamId(e.target.value)} className={INPUT}>
                <option value="">{t("newTeam")}</option>
                {teams.map((team) => (
                  <option key={team.id} value={team.id}>
                    {team.display_name}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!teamId && (
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("name")} *</span>
                <input
                  type="text"
                  maxLength={120}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className={INPUT}
                />
              </label>
              <label className="block space-y-1">
                <span className="text-base font-medium">{t("captain")}</span>
                <select
                  value={captain || chosen[0]?.member_id || ""}
                  onChange={(e) => setCaptain(e.target.value)}
                  className={INPUT}
                >
                  {chosen.map((c) => (
                    <option key={c.id} value={c.member_id ?? ""}>
                      {c.display_name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => void save()}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-60"
          >
            <Users className="h-5 w-5" aria-hidden="true" />
            {t(teamId ? "add" : "make", { count: chosen.length })}
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-base font-medium text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
    </section>
  );
}
