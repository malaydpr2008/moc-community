"use client";

import type { CategoryDetail, EventCategory, QuickPodiumResponse } from "@moc-community/api-client";
import { Check, Newspaper, Printer, Trash2, Trophy, Undo2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, Nothing, SOFT, Waits } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { PlacesLine, PlacesList, type PlaceName } from "@/components/domain/scoring/places-list";
import { orOffline } from "@/lib/connection";
import { clearCategoryPodium, fetchCategoryPodium, saveCategoryPodium } from "@/lib/events/api";
import { papersHref } from "@/lib/events/papers";
import { pickField } from "@/lib/pick";
import { hasFirst, samePlaces, tapRank, type PlaceRow } from "@/lib/places";
import { CHANGED_MEANWHILE } from "@/lib/seen";
import { cn } from "@/lib/utils";

type Entry = { id: string; status?: string; display_name?: string; display_name_hi?: string; village_unit?: string; village_unit_hi?: string };

type Answer = Awaited<ReturnType<typeof fetchCategoryPodium>>;

const rowsOf = (data: QuickPodiumResponse): PlaceRow[] =>
  data.places.map((p) => ({ id: p.registration_id, rank: p.rank, note: p.result_note }));

/** Who came first, second and third: a tap beside each name, and one that shows it to everybody (spec 081). */
export function GameWinners({
  game,
  group,
  detail,
  onChanged,
}: {
  game: { slug?: string };
  group: EventCategory;
  detail: CategoryDetail | null;
  onChanged: () => void;
}) {
  const t = useTranslations("places");
  const locale = useLocale();
  const { slug, may, say } = useEventDesk();
  /** As the site has them now; null while it loads. */
  const [site, setSite] = React.useState<QuickPodiumResponse | null>(null);
  const [tapped, setTapped] = React.useState<PlaceRow[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [asking, setAsking] = React.useState(false);
  const [problem, setProblem] = React.useState("");

  const take = React.useCallback((data: QuickPodiumResponse) => {
    setSite(data);
    setTapped(rowsOf(data));
  }, []);
  const load = React.useCallback(async () => {
    const res = await orOffline(fetchCategoryPodium(group.id));
    if (res.ok && res.data) take(res.data);
    else setProblem(res.status === 0 ? "offline" : res.status === 403 ? "forbidden" : "failed");
  }, [group.id, take]);
  React.useEffect(() => {
    void load();
  }, [load]);

  const names = React.useMemo<PlaceName[]>(
    () =>
      ((detail?.registrations ?? []) as unknown as Entry[])
        .filter((r) => r.status === "REGISTERED" || r.status === "CHECKED_IN")
        .map((r) => ({ id: r.id, name: pickField(locale, r, "display_name"), sub: pickField(locale, r, "village_unit") || undefined }))
        .sort((a, b) => a.name.localeCompare(b.name, locale)),
    [detail, locale],
  );

  const problemBox = problem && (
    <p role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}
    </p>
  );
  if (!detail || !site) return problemBox || <Waits />;

  const kept = rowsOf(site);
  // Somebody who left the list after they won is still on the site, but cannot be saved again.
  const all = [...names, ...site.places.filter((p) => !names.some((n) => n.id === p.registration_id)).map((p) => ({ id: p.registration_id, name: p.name }))];
  const rows = tapped.filter((r) => names.some((n) => n.id === r.id));
  const fromMatches = (detail.matches ?? []).length > 0;
  const changed = !samePlaces(kept, tapped);
  const shown = kept.length > 0;

  const send = async (request: Promise<Answer>, done: string) => {
    setBusy(true);
    setProblem("");
    const res: Answer = await orOffline(request);
    setBusy(false);
    setAsking(false);
    const code = String(res.errorBody?.code ?? "");
    if (!res.ok) {
      // Somebody else entered other names meanwhile: these are shown now.
      if (code === CHANGED_MEANWHILE) await load();
      return setProblem(res.status === 0 ? "offline" : code && t.has(`problem.${code}`) ? code : res.status === 403 ? "forbidden" : "failed");
    }
    if (res.data) take(res.data);
    else await load();
    say(t(done));
    onChanged();
  };

  return (
    <div className="space-y-4">
      {shown && !changed && (
        <div className={cn(SOFT, "space-y-3")}>
          <p className="flex items-center gap-2 font-bold">
            <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
            {t("onSite")}
          </p>
          <PlacesLine names={all} rows={kept} className="text-[17px]" />
          <div className="flex flex-wrap gap-2.5">
            <Go href={`/work/events/${slug}/news/new?group=${group.id}`} icon={Newspaper}>
              {t("write")}
            </Go>
            <Go href={`/events/${slug}/winners`} icon={Trophy}>
              {t("publicPage")}
            </Go>
          </div>
        </div>
      )}
      <p>{t(fromMatches ? "hintMatches" : group.stage_state ? "hintStage" : "hint")}</p>
      {names.length === 0 ? (
        <Nothing>{t("empty")}</Nothing>
      ) : (
        // While these places are being saved nothing else is taken: the answer would put it back.
        <PlacesList names={names} rows={rows} onTap={(id, rank) => !busy && setTapped(tapRank(rows, id, rank))} />
      )}
      {problemBox}
      {changed && (
        // Low, so that it leaves the names and their numbers free on a small phone.
        <div className="sticky bottom-20 z-10 space-y-1.5 rounded-xl border border-foreground bg-background p-2.5 shadow-lg lg:bottom-3">
          {rows.length > 0 && <PlacesLine names={all} rows={rows} />}
          <div className="flex gap-2">
            <Do look="dark" icon={Trophy} disabled={busy || !hasFirst(rows)} onClick={() => void send(saveCategoryPodium(group.id, rows, kept), "saved")} className="min-w-0 flex-1">
              {t(!hasFirst(rows) ? "needFirst" : shown ? "change" : "show")}
            </Do>
            <button
              type="button"
              disabled={busy}
              aria-label={t("back")}
              onClick={() => {
                setTapped(kept);
                setProblem("");
              }}
              className={cn(BUTTON, LINE, "w-13 shrink-0 px-0")}
            >
              <Undo2 className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
      {!changed && (
        <div className="flex flex-wrap gap-2.5">
          {/* Names that come from the matches go only if somebody had put others in their place. */}
          {shown && (!fromMatches || site.winners_published) && (
            <Do icon={Trash2} aria-expanded={asking} onClick={() => setAsking((v) => !v)}>
              {t(fromMatches ? "fromMatches" : "remove")}
            </Do>
          )}
          {group.format === "DIRECT_PODIUM" && names.length > 0 && may.manage && (
            <Go href={papersHref(slug, { game: game.slug, group: group.id, tick: ["places"] })} icon={Printer}>
              {t("sheet")}
            </Go>
          )}
        </div>
      )}
      {asking && !changed && (
        <div role="alert" className={cn(SOFT, "space-y-3")}>
          <p className="font-semibold">{t(fromMatches ? "fromMatchesAsk" : "removeAsk")}</p>
          <div className="flex flex-wrap gap-2.5">
            <Do disabled={busy} onClick={() => void send(clearCategoryPodium(group.id), "removed")} className="border-destructive text-destructive">
              {t(fromMatches ? "fromMatchesYes" : "removeYes")}
            </Do>
            <Do onClick={() => setAsking(false)}>{t("no")}</Do>
          </div>
        </div>
      )}
    </div>
  );
}
