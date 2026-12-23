"use client";

import type { ControlItem, ControlKind, ControlPlace } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useNames, type ItemDo } from "@/components/domain/control/bits";
import type { Finished } from "@/components/domain/control/finish-panel";
import type { Control, Target } from "@/components/domain/control/use-control";
import { orOffline } from "@/lib/connection";
import { announcedFor } from "@/lib/control-matches";
import { drawAction } from "@/lib/events/api";
import { pickField } from "@/lib/pick";

export interface LastTap {
  /** Without it there is nothing to undo. */
  id: string | null;
  text: string;
  what: string;
}

const target = (item: ControlItem): Target =>
  item.kind === "MATCH"
    ? { match_id: item.id }
    : item.kind === "PERFORMANCE"
      ? { performance_id: item.id }
      : item.kind === "RACE"
        ? { category_id: item.id }
        : { module_id: item.id };

/** Every tap of Control: save it, say what happened, and offer Undo. */
export function useItemDo(control: Control, open: (view: string) => void, close: () => void) {
  const t = useTranslations("control");
  const names = useNames();
  const locale = useLocale();
  const [last, setLast] = React.useState<LastTap | null>(null);
  const [trouble, setTrouble] = React.useState<string | null>(null);

  const tap = async (kind: ControlKind, on: Target, data: Record<string, unknown>, what: string, text: string) => {
    const id = await control.act(kind, on, data, what);
    setTrouble(null);
    setLast({ id: kind === "CALL_BOTH" ? null : id, text, what });
    close();
  };

  const label = (item: ControlItem, place: ControlPlace) =>
    item.kind === "MATCH" || item.kind === "PERFORMANCE" ? `${names.place(place)}: ${names.item(item, place)}` : names.place(place);

  const start = (item: ControlItem, place: ControlPlace, earlier = false) => {
    // A race is started with its game; its own places are entered at the end.
    const on: Target = item.kind === "RACE" ? { module_id: place.module_id } : target(item);
    void tap("START", on, earlier ? { after: "EARLIER" } : {}, label(item, place), t("said.START", { what: names.item(item, place) }));
  };

  // `open`: this page only offers matches that are not over. If somebody else was faster, the server
  // keeps both results for the admins instead of replacing the first.
  const finish = (item: ControlItem, place: ControlPlace, out: Finished | null) => {
    const what = names.item(item, place);
    const text = !out
      ? t("said.FINISHED", { what })
      : out.winner
        ? t("won", { name: names.side(out.winner === "A" ? item.side_a : item.side_b) })
        : t("said.LEVEL", { what });
    void tap("RESULT", target(item), { ...out, open: true }, label(item, place), text);
  };

  const leads = Boolean(control.board && (control.board.rights.manages || control.board.rights.phase));
  const act: ItemDo = {
    leads,
    games: control.board?.games ?? [],
    open,
    soon: (item, place, minutes) => {
      const time = names.time(announcedFor(new Date(control.now).toISOString(), minutes));
      void tap("READY", target(item), { minutes }, label(item, place), t("said.READY", { what: names.item(item, place), time }));
    },
    start,
    finish,
    later: (item, place) =>
      void tap("RESULT", target(item), { later: true }, label(item, place), t("said.LATER", { what: names.item(item, place) })),
    reopen: (item, place) => void tap("REOPEN", target(item), {}, label(item, place), t("said.REOPEN", { what: names.item(item, place) })),
    done: (item, place, next) =>
      void tap("DONE", target(item), next ? { next: true } : {}, label(item, place), t("said.DONE", { what: names.item(item, place) })),
    absent: (item, place) =>
      void tap("NOT_HERE", target(item), {}, label(item, place), t("said.ABSENT", { what: names.item(item, place) })),
    back: (item, place) => void tap("BACK", target(item), {}, label(item, place), t("said.BACK", { what: names.item(item, place) })),
    publish: (place) =>
      void tap("PUBLISH", { category_id: String(place.category_id) }, {}, names.place(place), t("said.PUBLISH", { what: names.place(place) })),
    settle: (need, chosen) => {
      const what = pickField(locale, need, "what");
      const other = chosen.id ?? need.results.find((r) => r.id)?.id;
      void tap("RESULT", { match_id: String(need.item_id) }, chosen.id ? { other } : { other, keep: true }, what, t("said.SETTLED"));
    },
    groups: (categoryId) =>
      void orOffline(drawAction(categoryId, "advance")).then((res) => {
        setTrouble(res.ok ? null : res.status === 0 ? "needsNet" : "groupsFailed");
        if (res.ok) setLast({ id: null, text: t("said.GROUPS"), what: "" });
        void control.reload();
      }),
  };

  const undoLast = async () => {
    if (!last?.id) return;
    await control.undo(last.id, last.what);
    setLast(null);
  };

  // A tap that was refused did not happen, and one that waits for internet is not yet seen by anybody.
  const shown = last && !control.refused.some((r) => r.tap === last.id) ? last : null;
  const waits = Boolean(shown?.id && control.problem === "offline" && control.isWaiting(shown.id));

  return { act, start, tap, label, last: shown, waits, setLast, undoLast, trouble };
}
