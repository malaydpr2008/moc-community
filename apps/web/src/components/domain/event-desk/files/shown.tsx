"use client";

import type { FileChange, FileGame, FileGroup, FileLeft, FileNote, FilePerson, FileTeam } from "@moc-community/api-client";
import { ChevronDown, Info, TriangleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Mark, PART } from "@/components/domain/event-desk/bits";
import { useFileWords } from "@/components/domain/event-desk/files/words";
import { leftByReason, needsLook } from "@/lib/events/files";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** With more games than this each one is closed at first. */
const OPEN_GAMES = 3;

function State({ status }: { status: "new" | "changed" | "same" }) {
  const t = useTranslations("desk.files.status");
  if (status === "same") return null;
  return <Mark mood={status === "new" ? "ok" : "warn"}>{t(status)}</Mark>;
}

function Remarks({ notes, changes = [], who }: { notes: readonly FileNote[]; changes?: readonly FileChange[]; who?: string }) {
  const words = useFileWords();
  if (!notes.length && !changes.length) return null;
  return (
    <ul className="space-y-0.5">
      {changes.map((c, n) => (
        <li key={`c${n}`} className="break-words">
          {words.change(c)}
        </li>
      ))}
      {notes.map((n, at) => {
        const look = needsLook([n]);
        const Icon = look ? TriangleAlert : Info;
        return (
          <li key={at} className={cn("flex items-start gap-1.5 break-words", look ? "font-semibold" : "text-muted-foreground")}>
            <Icon className="mt-1 h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="min-w-0">
              {who && `${who}: `}
              {words.note(n)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** "Arun One (Captain), Bharat Two". */
function usePersonText(): (p: FilePerson) => string {
  const locale = useLocale();
  return (p) => pickField(locale, p, "name") + (p.roles.length ? ` (${p.roles.join(", ")})` : "");
}

function Players({ label, people }: { label: string; people: readonly FilePerson[] }) {
  const text = usePersonText();
  if (!people.length) return null;
  return (
    <p className="break-words">
      <span className="text-muted-foreground">{label}: </span>
      {people.map(text).join(", ")}
    </p>
  );
}

function Team({ team }: { team: FileTeam }) {
  const t = useTranslations("desk.files.shown");
  const locale = useLocale();
  const words = useFileWords();
  const text = usePersonText();
  const of = (status: string) => team.players.filter((p) => p.status === status);
  return (
    <li className="space-y-1 py-2.5">
      <p className="flex flex-wrap items-center gap-2">
        <span className="break-words text-[17px] font-bold leading-6">{pickField(locale, team, "name")}</span>
        <State status={team.status} />
      </p>
      {team.status === "new" ? (
        <Players label={t("players")} people={team.players} />
      ) : (
        <>
          <Players label={t("playersNew")} people={of("new")} />
          <Players label={t("playersChanged")} people={of("changed")} />
          <Players label={t("playersSame")} people={of("same")} />
        </>
      )}
      {team.status === "new" && !team.players.length && <p className="text-muted-foreground">{t("noPlayers")}</p>}
      {team.out.length > 0 && <p className="break-words font-semibold">{t("out", { names: team.out.join(", ") })}</p>}
      <Remarks notes={team.notes} changes={team.changes} />
      {team.players.map((p, n) => (
        <React.Fragment key={n}>
          {p.fills.length > 0 && p.known && (
            <p className="break-words text-muted-foreground">{t("fills", { name: text(p), what: p.fills.map(words.field).join(", ") })}</p>
          )}
          <Remarks notes={p.notes} who={text(p)} />
        </React.Fragment>
      ))}
    </li>
  );
}

function Entry({ entry }: { entry: FilePerson }) {
  const t = useTranslations("desk.files.shown");
  const locale = useLocale();
  const words = useFileWords();
  const partner = pickField(locale, entry, "partner");
  return (
    <li className="space-y-0.5 py-1.5">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="break-words font-bold">{[pickField(locale, entry, "name"), partner].filter(Boolean).join(" & ")}</span>
        {entry.village && <span className="break-words text-muted-foreground">{entry.village}</span>}
        <State status={entry.status} />
      </p>
      {entry.looking && <p className="text-muted-foreground">{t("looking")}</p>}
      {entry.fills.length > 0 && entry.known && (
        <p className="break-words text-muted-foreground">{t("adds", { what: entry.fills.map(words.field).join(", ") })}</p>
      )}
      <Remarks notes={entry.notes} changes={entry.changes} />
    </li>
  );
}

function Group({ group }: { group: FileGroup }) {
  const t = useTranslations("desk.files.shown");
  const tEntry = useTranslations("library.entry");
  const locale = useLocale();
  const kind = group.kind === "GROUP" ? "TEAM" : group.kind;
  return (
    <section className="space-y-1 border-t border-border pt-3">
      <h3 className="flex flex-wrap items-center gap-2">
        <span className="break-words font-heading text-lg font-bold leading-6">{pickField(locale, group, "name")}</span>
        <span className="text-muted-foreground">{tEntry(kind)}</span>
        <State status={group.status} />
      </h3>
      {group.written_as.length > 0 && <p className="break-words text-muted-foreground">{t("called", { names: group.written_as.join(", ") })}</p>}
      <Remarks notes={group.notes} changes={group.changes} />
      {group.teams.length > 0 && (
        <ul className="divide-y divide-border">
          {group.teams.map((team, n) => (
            <Team key={n} team={team} />
          ))}
        </ul>
      )}
      {group.entries.length > 0 && (
        <ul className="gap-x-8 sm:grid sm:grid-cols-2 xl:grid-cols-3">
          {group.entries.map((entry, n) => (
            <Entry key={n} entry={entry} />
          ))}
        </ul>
      )}
    </section>
  );
}

export function ShownGames({ games }: { games: readonly FileGame[] }) {
  const t = useTranslations("desk.files.shown");
  const locale = useLocale();
  return (
    <div className="divide-y divide-border border-y border-border">
      {games.map((game, n) => {
        const teams = game.groups.reduce((k, g) => k + g.teams.length, 0);
        const entries = game.groups.reduce((k, g) => k + g.entries.length, 0);
        const inside = [
          t("groups", { count: game.groups.length }),
          teams > 0 && t("teams", { count: teams }),
          entries > 0 && t("entries", { count: entries }),
        ].filter(Boolean);
        return (
          <details key={game.id ?? `${n}-${game.name}`} open={games.length <= OPEN_GAMES || undefined} className="group/game">
            <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 py-2 hover:bg-secondary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className={cn(PART, "break-words")}>{pickField(locale, game, "name")}</span>
                  <State status={game.status} />
                </span>
                <span className="block text-muted-foreground">{inside.join(" · ")}</span>
              </span>
              <ChevronDown className="h-5 w-5 shrink-0 text-muted-foreground group-open/game:rotate-180" aria-hidden="true" />
            </summary>
            <div className="space-y-4 pb-4">
              {game.written_as.length > 0 && <p className="break-words text-muted-foreground">{t("called", { names: game.written_as.join(", ") })}</p>}
              <Remarks notes={game.notes} changes={game.changes} />
              {game.groups.map((group, k) => (
                <Group key={group.id ?? `${k}-${group.name}`} group={group} />
              ))}
            </div>
          </details>
        );
      })}
    </div>
  );
}

/** The lines that were not taken, with the reason. */
export function ShownLeft({ left }: { left: readonly FileLeft[] }) {
  const words = useFileWords();
  return (
    <div className="space-y-4">
      {leftByReason(left).map(({ why, lines }) => (
        <section key={why} className="space-y-1">
          <h3 className="break-words text-[17px] font-bold leading-6">{words.why(why)}</h3>
          <ul className="max-h-96 divide-y divide-border overflow-y-auto border-y border-border">
            {lines.map((l, n) => (
              <li key={n} className="flex flex-wrap gap-x-3 py-1.5">
                <span className="shrink-0 text-muted-foreground">{words.place(l)}</span>
                <span className="min-w-0 break-words">{l.text}</span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
