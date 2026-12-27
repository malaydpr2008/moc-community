"use client";

import type { EmptyListsPreview } from "@moc-community/api-client";
import { Check, Download, FileUp, LockOpen, RotateCw, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, OpenRow, PART, Pick, Rows, SOFT } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { useSync } from "@/components/domain/sync-provider";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { deskHref, gameHref } from "@/lib/event-desk";
import { isNameOf, notSure, whatGoes, type Goes } from "@/lib/events/clean-up";
import { emptyLists, previewEmptyLists, type EmptyWhere } from "@/lib/events/clean-up-api";
import { getEntriesFile } from "@/lib/events/files-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const KNOWN = new Set(["wrong_name", "changed", "lists_locked"]);

/** More names than this are folded away: the button must not stand far below them. */
const NAMES_SAID = 6;

/** What more there is to say about a line: how much of it was used already. */
const USED: Partial<Record<Goes, "by_themselves" | "played" | "on_stage">> = {
  entries: "by_themselves",
  matches: "played",
  stage: "on_stage",
};

/** Spec 077: after a wrong list all names go in one step, from a group, a game or the whole event. */
export function RemoveAll({ start }: { start: EmptyWhere }) {
  const t = useTranslations("desk.files.remove");
  const tClean = useTranslations("cleanUp");
  const locale = useLocale();
  const { slug, festival, reload, say } = useEventDesk();
  const { isOnline, syncNow } = useSync();
  const [where, setWhere] = React.useState(start);
  const [shown, setShown] = React.useState<EmptyListsPreview | null>(null);
  const [people, setPeople] = React.useState(true);
  const [typed, setTyped] = React.useState("");
  const [asking, setAsking] = React.useState(false);
  const [busy, setBusy] = React.useState<"" | "copy" | "remove">("");
  const [error, setError] = React.useState("");
  const [done, setDone] = React.useState("");
  /** The answer to an older question must not stand under a newer one. */
  const asked = React.useRef(0);
  const answer = React.useRef<HTMLDivElement>(null);

  const look = React.useCallback(async () => {
    const mine = (asked.current += 1);
    const res = await orOffline(previewEmptyLists(slug, where));
    if (asked.current !== mine) return;
    setShown(res.ok ? res.data : null);
    if (!res.ok) setError(res.status === 0 ? "offline" : "load");
  }, [slug, where]);

  React.useEffect(() => {
    setShown(null);
    void look();
  }, [look]);

  // The button is far below the place where the answer stands.
  React.useEffect(() => {
    if (done || error) answer.current?.scrollIntoView({ block: "center" });
  }, [done, error]);

  if (!festival) return null;
  const game = festival.modules.find((m) => m.id === where.game);
  const group = game?.categories.find((c) => c.id === where.group);
  const count = (groups: readonly { registrations_count?: number }[]) =>
    groups.reduce((n, g) => n + (g.registrations_count ?? 0), 0);
  const name = game
    ? [pickField(locale, game, "name"), group && pickField(locale, group, "name")].filter(Boolean).join(", ")
    : pickField(locale, festival, "title");

  const choose = (next: EmptyWhere) => {
    setWhere(next);
    setTyped("");
    setAsking(false);
    setError("");
    setDone("");
  };

  const goes = shown ? whatGoes(shown, people) : [];
  const nothing = shown !== null && whatGoes(shown, true).length === 0;
  const many = (what: Goes, of: EmptyListsPreview) => t(`goes.${what}`, { count: what === "teams" ? of.teams.length : of[what] });

  const copy = async () => {
    setBusy("copy");
    const res = await getEntriesFile(slug, "xlsx", { staff: true, hindi: true, game: where.game, group: where.group, lang: locale });
    setBusy("");
    if (res.ok) say(t("copied", { name: res.filename ?? "" }));
    else setError(res.status === 0 ? "offline" : "copy");
  };

  const remove = async () => {
    if (!shown) return;
    setError("");
    setDone("");
    if (!isOnline) return setError("offline");
    setBusy("remove");
    const res = await orOffline(emptyLists(slug, where, { people, confirm: typed, seen: shown.seen }));
    const gone = res.ok ? res.data : null;
    if (gone) {
      const said = whatGoes(gone, true).map((what) => (what === "people" ? t("donePeople", { count: gone.people }) : many(what, gone)));
      setDone(t("done", { name, what: said.join(", ") }));
      setTyped("");
      // Phones drop the copies they keep, this one at once.
      void syncNow();
    }
    setAsking(false);
    setShown(null);
    await reload();
    await look();
    if (!gone) {
      const code = String(res.errorBody?.code ?? "");
      setError(KNOWN.has(code) ? code : notSure(res.status) ? "unsure" : res.status === 403 ? "forbidden" : "failed");
    }
    setBusy("");
  };

  const lists = game?.slug ? gameHref(slug, game.slug, "entries", group?.id) : deskHref(slug, "games");
  const others = [
    { key: "file", href: deskHref(slug, "files", { part: "past" }) },
    { key: "name", href: lists },
    { key: "game", href: game?.slug ? gameHref(slug, game.slug, "settings") : deskHref(slug, "games") },
    { key: "event", href: `/work/events/${encodeURIComponent(slug)}/delete` },
    { key: "fresh", href: "/work/settings/fresh-start" },
  ] as const;

  return (
    <div className="space-y-7">
      <section className="space-y-4">
        <p>{t("lead")}</p>
        <div className="flex flex-wrap items-center gap-2.5">
          <span aria-hidden="true" className="font-semibold max-sm:w-full">
            {t("from")}
          </span>
          <Pick
            label={t("from")}
            value={game?.id ?? ""}
            onChange={(id) => choose({ game: id, group: "" })}
            options={[
              { value: "", text: t("event", { count: count(festival.modules.flatMap((m) => m.categories)) }) },
              ...festival.modules.map((m) => ({
                value: m.id,
                text: t("of", { name: pickField(locale, m, "name"), count: count(m.categories) }),
              })),
            ]}
            className="sm:max-w-sm"
          />
          {game && game.categories.length > 1 && (
            <Pick
              label={t("group")}
              value={group?.id ?? ""}
              onChange={(id) => choose({ game: game.id, group: id })}
              options={[
                { value: "", text: t("allGroups") },
                ...game.categories.map((c) => ({
                  value: c.id,
                  text: t("of", { name: pickField(locale, c, "name"), count: c.registrations_count ?? 0 }),
                })),
              ]}
              className="sm:max-w-sm"
            />
          )}
        </div>

        {done && (
          <div ref={answer} role="status" className={cn(SOFT, "space-y-3")}>
            <p className="flex items-start gap-2 font-bold">
              <Check className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <span className="min-w-0 break-words">{done}</span>
            </p>
            <div className="flex flex-wrap gap-2.5">
              <Go look="dark" icon={FileUp} href={deskHref(slug, "files", { game: game?.slug })}>
                {t("bringIn")}
              </Go>
              <Go href={lists}>{t("toLists")}</Go>
            </div>
          </div>
        )}
        {error && (
          <div ref={answer} role="alert" className="font-semibold text-destructive">
            {t(`error.${error}`)}
          </div>
        )}
        {!shown && error && (
          <Do
            icon={RotateCw}
            onClick={() => {
              setError("");
              void look();
            }}
          >
            {t("again")}
          </Do>
        )}
        {!shown && !error && <LoadingBox className="h-48 rounded-xl bg-secondary" />}
        {nothing && !done && <p className={SOFT}>{t("nothing", { name })}</p>}
      </section>

      {shown && !nothing && (
        <>
          <section className="space-y-3">
            <h2 className={PART}>{t("whatGoes", { name })}</h2>
            <Rows className="border-y border-border">
              {goes.map((what) => {
                const used = USED[what];
                return (
                  <li key={what} className="py-2.5">
                    <span className="font-bold">{many(what, shown)}</span>
                    {used && shown[used] > 0 && <span className="block text-muted-foreground">{t(`used.${used}`, { count: shown[used] })}</span>}
                    {what === "teams" && <Names names={shown.teams} />}
                  </li>
                );
              })}
            </Rows>
            {shown.people + shown.teams.length > 0 && (
              <label className="flex min-h-12 cursor-pointer items-start gap-3 py-1">
                <input
                  type="checkbox"
                  checked={people}
                  onChange={(e) => {
                    setPeople(e.target.checked);
                    setAsking(false);
                  }}
                  className="mt-0.5 h-6 w-6 shrink-0 accent-foreground"
                />
                <span className="min-w-0">
                  <span className="block font-semibold">{t("people")}</span>
                  <span className="block text-muted-foreground">{t("peopleHint")}</span>
                </span>
              </label>
            )}
          </section>

          {shown.entries + shown.withdrawn > 0 && (
            <section className="space-y-3">
              <h2 className={PART}>{t("copy")}</h2>
              <p>{t("copyText")}</p>
              <Do icon={Download} disabled={busy !== ""} onClick={() => void copy()}>
                {t(busy === "copy" ? "copying" : "copyDo")}
              </Do>
            </section>
          )}

          {shown.locked ? (
            <section className={cn(SOFT, "space-y-3")}>
              <p className="font-semibold">{t("locked")}</p>
              <Go icon={LockOpen} href={deskHref(slug, "entries", { part: "lists" })}>
                {t("lockedGo")}
              </Go>
            </section>
          ) : (
            <section className="space-y-3">
              {shown.type_name && (
                <div className="max-w-md space-y-2">
                  <Label htmlFor="remove-all-name">{tClean("typeName", { name: pickField(locale, festival, "title") })}</Label>
                  <Input
                    id="remove-all-name"
                    value={typed}
                    autoComplete="off"
                    onChange={(e) => setTyped(e.target.value)}
                    className="min-h-12"
                  />
                </div>
              )}
              {asking ? (
                <div role="alert" className={cn(SOFT, "space-y-3")}>
                  <p className="break-words font-semibold">{t("ask", { name })}</p>
                  <div className="flex flex-wrap gap-2.5">
                    <Red disabled={busy !== ""} onClick={() => void remove()}>
                      {t(busy === "remove" ? "removing" : "yes")}
                    </Red>
                    <Do disabled={busy !== ""} onClick={() => setAsking(false)}>
                      {t("no")}
                    </Do>
                  </div>
                </div>
              ) : (
                <Red
                  disabled={busy !== "" || goes.length === 0 || (shown.type_name && !isNameOf(typed, festival))}
                  // Whoever has typed the name was asked already.
                  onClick={() => (shown.type_name ? void remove() : setAsking(true))}
                >
                  {busy === "remove" ? t("removing") : shown.entries > 0 ? t("do", { count: shown.entries }) : t("doRest")}
                </Red>
              )}
            </section>
          )}

          <section className="space-y-1.5">
            <h2 className={PART}>{t("whatStays")}</h2>
            <p>{t("stays")}</p>
            {shown.people_stay > 0 && <p>{t("peopleStay", { count: shown.people_stay })}</p>}
            {shown.teams_stay > 0 && <p>{t("teamsStay", { count: shown.teams_stay })}</p>}
          </section>
        </>
      )}

      <section className="space-y-1.5">
        <h2 className={PART}>{t("others")}</h2>
        <Rows className="border-y border-border">
          {others.map(({ key, href }) => (
            <OpenRow key={key} href={href} title={t(`other.${key}`)}>
              {t(`otherSub.${key}`)}
            </OpenRow>
          ))}
        </Rows>
      </section>
    </div>
  );
}

function Names({ names }: { names: readonly string[] }) {
  const t = useTranslations("desk.files.remove");
  const all = <span className="block break-words text-muted-foreground">{names.join(", ")}</span>;
  if (names.length <= NAMES_SAID) return all;
  return (
    <details>
      <summary className="flex min-h-12 cursor-pointer items-center gap-1 text-muted-foreground underline underline-offset-4">{t("names")}</summary>
      {all}
    </details>
  );
}

function Red({ children, ...rest }: Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "className">) {
  return (
    <button
      type="button"
      {...rest}
      className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-destructive px-5 font-bold text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50 max-sm:w-full"
    >
      <Trash2 className="h-5 w-5 shrink-0" aria-hidden="true" />
      {children}
    </button>
  );
}
