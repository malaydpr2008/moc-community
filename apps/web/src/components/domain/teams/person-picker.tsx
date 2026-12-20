"use client";

import type { TeamPerson } from "@moc-community/api-client";
import { Plus, Search, UserPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { searchTeamPeople } from "@/lib/events/api";
import { mediaPath } from "@/lib/site/shared";
import { initials } from "@/lib/teams";

import { btn, input } from "./team-bits";

/**
 * Spec 017: find a member or card by name, or (when `onNew` is given) add a new person.
 * Names and photos only.
 */
export function PersonPicker({
  teamId,
  busy,
  actionLabel,
  onPick,
  onNew,
  hideInSquad = false,
}: {
  teamId: string;
  busy: boolean;
  actionLabel: string;
  onPick: (person: TeamPerson) => void;
  onNew?: (name: string) => void;
  hideInSquad?: boolean;
}) {
  const t = useTranslations("teams");
  const [q, setQ] = useState("");
  const [found, setFound] = useState<TeamPerson[] | null>(null);

  useEffect(() => {
    const text = q.trim();
    if (text.length < 2) {
      setFound(null);
      return;
    }
    const handle = setTimeout(() => {
      void searchTeamPeople(teamId, text).then((res) => {
        if (res.ok && res.data) setFound(res.data);
      });
    }, 250);
    return () => clearTimeout(handle);
  }, [q, teamId]);

  const list = (found ?? []).filter((p) => !(hideInSquad && p.in_squad));

  return (
    <div className="space-y-3">
      <label className="relative block">
        <span className="sr-only">{t("findPerson")}</span>
        <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" />
        <input
          type="search"
          className={`${input} pl-10`}
          value={q}
          placeholder={t("searchPlaceholder")}
          onChange={(e) => setQ(e.target.value)}
          autoFocus
        />
      </label>
      {found !== null && list.length === 0 && (
        <p className="text-sm text-muted-foreground">{t("noMatch")}</p>
      )}
      <ul className="space-y-2">
        {list.map((p) => (
          <li key={p.id} className="flex min-h-14 items-center gap-3 rounded-lg border border-border p-2">
            <Face name={p.full_name} url={p.avatar_url} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-base font-semibold">{p.full_name}</p>
              {p.is_card && <p className="text-xs text-muted-foreground">{t("card")}</p>}
            </div>
            {p.in_squad && !hideInSquad ? (
              <span className="text-sm text-muted-foreground">{t("inSquad")}</span>
            ) : (
              <button type="button" className={btn} disabled={busy} onClick={() => onPick(p)}>
                <Plus className="h-4 w-4" />
                {actionLabel}
              </button>
            )}
          </li>
        ))}
      </ul>
      {onNew && q.trim().length >= 2 && (
        <div className="space-y-1 rounded-lg border border-dashed border-border p-3">
          <button
            type="button"
            className={`${btn} w-full`}
            disabled={busy}
            onClick={() => {
              onNew(q.trim());
              setQ("");
            }}
          >
            <UserPlus className="h-4 w-4" />
            {t("addNew", { name: q.trim() })}
          </button>
          <p className="text-xs text-muted-foreground">{t("newPersonHint")}</p>
        </div>
      )}
    </div>
  );
}

export function Face({ name, url }: { name: string; url: string | null | undefined }) {
  const src = mediaPath(url);
  if (src) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt="" className="h-11 w-11 shrink-0 rounded-full object-cover" />;
  }
  return (
    <span
      aria-hidden
      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-muted text-sm font-bold"
    >
      {initials(name)}
    </span>
  );
}
