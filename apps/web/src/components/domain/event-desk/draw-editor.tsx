"use client";

import type {
  DrawState,
  DrawTemplateList,
  DrawTemplateOption,
} from "@moc-community/api-client";
import {
  ArrowLeftRight,
  Dices,
  Eraser,
  FileSpreadsheet,
  Lock,
  ListOrdered,
  Printer,
  Search,
  Undo2,
  Unlock,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { BracketTabsMobile } from "@/components/domain/BracketTabsMobile";
import { BracketTreeDesktop } from "@/components/domain/BracketTreeDesktop";
import { Do, Go, Mark, SMALL } from "@/components/domain/event-desk/bits";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { BracketExcelDialog } from "@/components/domain/events/bracket-excel-dialog";
import { LevelSides } from "@/components/domain/scoring/level-sides";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  BYE,
  clearSlot,
  groupChunks,
  lockProblems,
  pairs,
  place,
  revealOrder,
  smallGroups,
  swap,
  unplaced,
  type Slot,
} from "@/lib/draw";
import {
  drawAction,
  fetchCategoryDetail,
  fetchDraw,
  fetchDrawTemplates,
  saveDraw,
  startDraw,
} from "@/lib/events/api";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type Entry = DrawState["entries"][number];
type Confirm = {
  kind: "lock" | "unlock" | "restart" | "again" | "advance" | "continueUnpaired";
  template?: DrawTemplateOption;
} | null;

const btn = cn(BUTTON, SMALL, LINE);
const dark = cn(BUTTON, SMALL, DARK);

/** Spec 012: choose a template, place entries (or groups), fill by seeding or lots, lock. */
export function DrawEditor({
  categoryId,
  slug,
  entriesHref,
  matchesHref,
  onChanged,
}: {
  categoryId: string;
  /** For the page to print. */
  slug: string;
  entriesHref: string;
  matchesHref: string;
  /** The draw was locked or opened again: the matches changed with it. */
  onChanged?: () => void;
}) {
  const t = useTranslations("draw");
  const tExcel = useTranslations("bracketExcel");
  const locale = useLocale();

  const [state, setState] = useState<DrawState | null>(null);
  const [templates, setTemplates] = useState<DrawTemplateList | null>(null);
  const [groupName, setGroupName] = useState("");
  const [matches, setMatches] = useState<LocalMatchRecord[]>([]);
  const [forbidden, setForbidden] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState<"" | "saving" | "saved">("");
  const [sheetSlot, setSheetSlot] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [swapMode, setSwapMode] = useState(false);
  const [swapFrom, setSwapFrom] = useState<number | null>(null);
  const [undo, setUndo] = useState<Slot[][]>([]);
  const [hidden, setHidden] = useState<Set<number>>(new Set());
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [unpairedAck, setUnpairedAck] = useState(false);
  const [excelOpen, setExcelOpen] = useState(false);

  const version = useRef(0);
  const pending = useRef<Slot[] | null>(null);
  const inFlight = useRef(false);

  const problem = useCallback(
    (code: string | null) => {
      const key = `problem.${(code ?? "").trim()}`;
      return t.has(key) ? t(key) : t("problem.other");
    },
    [t],
  );

  const take = useCallback((data: DrawState) => {
    version.current = data.draw?.version ?? 0;
    setState(data);
  }, []);

  const load = useCallback(async () => {
    const [d, tl, cat] = await Promise.all([
      fetchDraw(categoryId),
      fetchDrawTemplates(categoryId),
      fetchCategoryDetail(categoryId),
    ]);
    if (d.status === 403 || tl.status === 403) {
      setForbidden(true);
      return;
    }
    if (d.ok && d.data) take(d.data);
    if (tl.ok && tl.data) setTemplates(tl.data);
    if (cat.ok && cat.data) {
      setGroupName(pickField(locale, cat.data, "name"));
      setMatches((cat.data.matches ?? []) as unknown as LocalMatchRecord[]);
    }
  }, [categoryId, locale, take]);

  useEffect(() => {
    void load();
  }, [load]);

  const draw = state?.draw ?? null;
  const entries = useMemo(() => state?.entries ?? [], [state]);
  const unpairedCount = state?.unpaired_count ?? 0;
  const byId = useMemo(() => new Map(entries.map((e) => [e.id, e])), [entries]);
  const slots: Slot[] = useMemo(() => (draw?.slots ?? []) as Slot[], [draw]);
  const knockout = draw?.kind === "KNOCKOUT";
  const grouped = draw?.kind === "GROUPS_KNOCKOUT";
  const groupSize = state?.group_size ?? 0;
  const locked = draw?.state === "LOCKED";
  const waiting = useMemo(() => unplaced(entries, slots), [entries, slots]);
  const blockers = lockProblems(slots, knockout);
  // Groups may keep empty places; each group needs enough players to send some through.
  const tooSmall = grouped
    ? smallGroups(slots, groupSize, Math.max(2, draw?.advance ?? 2))
    : [];
  const emptyStops = grouped ? 0 : blockers.empty;
  const byesWanted =
    knockout && draw ? Math.max(0, draw.places - entries.length) : 0;
  const lastFill = draw?.fills?.length
    ? draw.fills[draw.fills.length - 1]
    : null;

  // --- saving the draft (one request at a time, the latest slots win) ---
  const flush = useCallback(async () => {
    if (inFlight.current || !pending.current) return;
    inFlight.current = true;
    const next = pending.current;
    pending.current = null;
    setSaving("saving");
    const res = await saveDraw(categoryId, next, version.current);
    inFlight.current = false;
    if (res.ok && res.data) {
      version.current = res.data.draw?.version ?? version.current;
      if (pending.current) {
        void flush();
        return;
      }
      setState(res.data);
      setSaving("saved");
    } else {
      setSaving("");
      setError(problem(res.error));
      await load();
    }
  }, [categoryId, load, problem]);

  const change = (next: Slot[]) => {
    if (!state?.draw) return;
    setUndo((u) => [...u.slice(-19), slots]);
    setState({ ...state, draw: { ...state.draw, slots: next } });
    pending.current = next;
    setError(null);
    void flush();
  };

  const act = async (
    run: () => Promise<{
      ok: boolean;
      data: DrawState | null;
      error: string | null;
    }>,
    done?: string,
  ) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await run();
    setBusy(false);
    if (res.ok && res.data) {
      take(res.data);
      setUndo([]);
      if (done) setNotice(done);
      return res.data;
    }
    setError(problem(res.error));
    return null;
  };

  const choose = async (template: DrawTemplateOption) => {
    if (draw && !choosing && slots.some(Boolean)) {
      setConfirm({ kind: "restart", template });
      return;
    }
    const data = await act(() => startDraw(categoryId, template.id));
    if (data) setChoosing(false);
  };

  const fill = async (how: "seeding" | "lots") => {
    const before = slots;
    const data = await act(() => drawAction(categoryId, "fill", { how }));
    show(before, data, how);
  };

  /** Everybody goes back into the bowl, and the lots are drawn once more. */
  const again = async () => {
    const empty = slots.map((): Slot => null);
    const cleared = await act(() => saveDraw(categoryId, empty, version.current));
    if (!cleared) return void load();
    show(empty, await act(() => drawAction(categoryId, "fill", { how: "lots" })), "lots");
  };

  const show = (before: Slot[], data: DrawState | null, how: "seeding" | "lots") => {
    if (!data?.draw || how !== "lots") return;
    const order = data.draw.fills?.[data.draw.fills.length - 1]?.order ?? [];
    const reveal = revealOrder(before, data.draw.slots as Slot[], order);
    setHidden(new Set(reveal));
    const step = reveal.length > 24 ? 150 : 300;
    reveal.forEach((index, i) => {
      window.setTimeout(
        () => {
          setHidden((h) => {
            const next = new Set(h);
            next.delete(index);
            return next;
          });
        },
        step * (i + 1),
      );
    });
  };

  const tapSlot = async (index: number) => {
    if (swapMode) {
      if (swapFrom === null) {
        setSwapFrom(index);
        return;
      }
      const from = swapFrom;
      setSwapFrom(null);
      if (from === index) return;
      if (locked) {
        await act(
          () => drawAction(categoryId, "swap", { a: from, b: index }),
          t("swapped"),
        );
      } else {
        change(swap(slots, from, index));
      }
      return;
    }
    if (locked) return;
    setSearch("");
    setSheetSlot(index);
  };

  const confirmYes = async () => {
    const c = confirm;
    setConfirm(null);
    if (!c) return;
    if (c.kind === "continueUnpaired") {
      setUnpairedAck(true);
      return;
    }
    if (c.kind === "again") return void again();
    const said = { lock: "lockedNotice", unlock: "unlockedNotice", advance: "advancedNotice" } as const;
    if (c.kind === "lock" || c.kind === "unlock" || c.kind === "advance") {
      const kind = c.kind;
      const data = await act(() => drawAction(categoryId, kind), t(said[kind]));
      if (!data) return;
      setSwapMode(false);
      await load();
      onChanged?.();
      return;
    }
    if (c.kind === "restart" && c.template) {
      const data = await act(() => startDraw(categoryId, c.template!.id));
      if (data) setChoosing(false);
    }
  };

  const entryLabel = (e: Entry) =>
    `${e.seed_number ? `#${e.seed_number} ` : ""}${e.display_name}`;
  const slotLabel = (value: Slot) => {
    if (!value) return null;
    if (value === BYE) return t("bye");
    const e = byId.get(value);
    return e ? entryLabel(e) : t("notEntered");
  };

  const sheetChoices = waiting.filter((e) =>
    e.display_name.toLowerCase().includes(search.trim().toLowerCase()),
  );

  // --- render ---
  if (forbidden) return <p className="rounded-xl bg-secondary p-5">{t("forbidden")}</p>;
  if (!state && !templates) return <LoadingBox className="h-64 rounded-xl bg-secondary" />;

  const lockStops =
    busy || saving === "saving" || emptyStops > 0 || tooSmall.length > 0 || blockers.twoByes.length > 0;
  const tree = locked && knockout && !swapMode && matches.length > 0;
  const swapButton = (text: string) => (
    <Do
      icon={ArrowLeftRight}
      aria-pressed={swapMode}
      look={swapMode ? "dark" : "line"}
      onClick={() => {
        setSwapMode((v) => !v);
        setSwapFrom(null);
      }}
    >
      {swapMode ? t("swapDone") : text}
    </Do>
  );
  const fillButtons = (
    <>
      <Do icon={Dices} disabled={busy || saving === "saving"} onClick={() => void fill("lots")}>
        {t("drawLots")}
      </Do>
      <Do icon={ListOrdered} disabled={busy || saving === "saving"} onClick={() => void fill("seeding")}>
        {t("fillSeeding")}
      </Do>
    </>
  );
  const excel = (
    <Do icon={FileSpreadsheet} onClick={() => setExcelOpen(true)}>
      {tExcel("button")}
    </Do>
  );

  return (
    <div className="space-y-4">
      {error && (
        <p
          role="alert"
          className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-lg bg-emerald-100 px-3 py-2 text-base text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          {notice}
        </p>
      )}

      {unpairedCount > 0 && !locked && (
        <div
          role="alert"
          className="space-y-3 rounded-xl border border-amber-400 bg-amber-50 p-4 text-amber-950 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <p className="text-base font-semibold">
            {t("unpairedWarning", { count: unpairedCount })}
          </p>
          <div className="flex flex-wrap gap-2">
            <Go href={entriesHref} look="dark">
              {t("pairFirst")}
            </Go>
            {!unpairedAck && (
              <button
                type="button"
                onClick={() => setConfirm({ kind: "continueUnpaired" })}
                className="inline-flex min-h-12 items-center justify-center rounded-lg border border-amber-500 bg-background px-4 text-base font-semibold text-foreground hover:bg-muted"
              >
                {t("continueWithout")}
              </button>
            )}
          </div>
          {unpairedAck && (
            <p className="text-base font-medium">{t("unpairedAcknowledged")}</p>
          )}
        </div>
      )}

      {templates && !templates.bracket && (
        <p className="rounded-xl border border-border bg-card p-5 text-base">
          {t("noBracket")}
        </p>
      )}

      {templates?.bracket && (!draw || choosing) && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold">{t("chooseTitle")}</h2>
          <p className="text-base text-muted-foreground">{t("chooseHint")}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {templates.templates.map((tpl) => (
              <button
                key={tpl.id}
                type="button"
                disabled={!tpl.fits || busy}
                onClick={() => void choose(tpl)}
                className={cn(
                  "flex min-h-24 flex-col items-start gap-1 rounded-xl border bg-card p-4 text-left",
                  tpl.fits
                    ? "border-border hover:border-primary"
                    : "border-dashed border-border opacity-60",
                  draw?.template_id === tpl.id &&
                    "border-primary ring-2 ring-primary/30",
                )}
              >
                <span className="text-base font-bold">
                  {pickField(locale, tpl, "name")}
                </span>
                <span className="text-base text-muted-foreground">
                  {tpl.kind === "GROUPS_KNOCKOUT"
                    ? t("groupsFacts", {
                        groups: tpl.groups ?? 0,
                        advance: tpl.advance ?? 0,
                        matches: tpl.matches,
                      })
                    : tpl.kind === "KNOCKOUT"
                      ? t("knockoutFacts", {
                          places: tpl.places,
                          byes: tpl.byes,
                          matches: tpl.matches,
                        })
                      : t("matchesFact", { matches: tpl.matches })}
                </span>
                {!tpl.fits && (
                  <span className="text-base font-semibold text-amber-700 dark:text-amber-400">
                    {t.has(`reason.${tpl.reason}`)
                      ? t(`reason.${tpl.reason}`, { value: tpl.value ?? 0 })
                      : t("reason.other")}
                  </span>
                )}
              </button>
            ))}
          </div>
          {draw && (
            <button
              type="button"
              className={btn}
              onClick={() => setChoosing(false)}
            >
              {t("keepTemplate")}
            </button>
          )}
        </section>
      )}

      {draw && !choosing && (
        <>
          <div className="flex flex-wrap items-center gap-3 rounded-xl bg-secondary p-3.5">
            <div className="min-w-0 flex-[1_1_260px]">
              <p className="flex flex-wrap items-center gap-2">
                <strong>{pickField(locale, draw, "template_name")}</strong>
                <Mark mood={locked ? "ok" : "warn"}>{locked ? t("stateLocked") : t("stateDraft")}</Mark>
              </p>
              <p className="text-muted-foreground">
                {grouped
                  ? t("groupsFact", {
                      groups: groupSize ? Math.round(draw.places / groupSize) : 0,
                      size: groupSize,
                      advance: draw.advance,
                    })
                  : knockout
                    ? t("placesFact", { places: draw.places, byes: byesWanted })
                    : t("leagueFact", { count: draw.places })}
                {draw.third_place ? ` · ${t("withThird")}` : ""}
              </p>
              {!locked && <p>{t("lockMakes")}</p>}
              {locked && draw.locked_by_name && <p>{t("lockedBy", { name: draw.locked_by_name })}</p>}
              {lastFill?.how === "lots" && (
                <p>{t("lotsBy", { name: lastFill.by || "—", count: lastFill.order.length })}</p>
              )}
              {locked && state?.started && !grouped && <p>{t("startedHint")}</p>}
              {!locked && (saving || !lockStops) && (
                <p className="text-muted-foreground" aria-live="polite">
                  {saving === "saving" ? t("saving") : saving === "saved" ? t("saved") : t("draftHint")}
                </p>
              )}
            </div>
            {locked ? (
              <Go href={matchesHref} look="dark" className="w-full sm:w-auto">
                {t("toMatches")}
              </Go>
            ) : (
              <Do
                look="dark"
                icon={Lock}
                className="w-full sm:w-auto"
                disabled={lockStops}
                onClick={() => setConfirm({ kind: unpairedCount > 0 && !unpairedAck ? "continueUnpaired" : "lock" })}
              >
                {t("lock")}
              </Do>
            )}
            {!locked && (
              <div className="w-full space-y-1 empty:hidden">
                {emptyStops > 0 && <p>{t("emptyLeft", { count: blockers.empty })}</p>}
                {grouped && blockers.empty > 0 && tooSmall.length === 0 && (
                  <p className="text-muted-foreground">{t("groupEmptyOk", { count: blockers.empty })}</p>
                )}
                {blockers.twoByes.length > 0 && (
                  <p className="font-semibold text-destructive">{t("twoByes", { matches: blockers.twoByes.join(", ") })}</p>
                )}
                {(grouped || blockers.empty === 0) && waiting.length > 0 && (
                  <p className="font-semibold">{t("leftOut", { count: waiting.length })}</p>
                )}
              </div>
            )}
          </div>

          {!locked && waiting.length > 0 && <div className="flex flex-wrap gap-2.5">{fillButtons}</div>}
          {swapMode && (
            <div className="flex flex-wrap items-center gap-3 rounded-xl bg-accent p-3.5 text-accent-foreground">
              <p className="min-w-0 flex-1 font-semibold" role="status">
                {swapFrom === null ? t("swapPickFirst") : t("swapPickSecond")}
              </p>
              {swapButton("")}
            </div>
          )}
          {locked && grouped && (
            <section className="space-y-3 rounded-xl border border-border bg-card p-4">
              <p className="font-semibold">
                {state?.knockout_filled ? t("knockoutReady") : state?.groups_done ? t("groupsDone") : t("groupsPlaying")}
              </p>
              <LevelSides
                categoryId={categoryId}
                level={state?.level ?? []}
                onSaved={async () => {
                  await load();
                  onChanged?.();
                }}
              />
              {state?.groups_done && !state?.knockout_filled && (
                <Do look="dark" disabled={busy} onClick={() => setConfirm({ kind: "advance" })} className="w-full">
                  {t("advance")}
                </Do>
              )}
            </section>
          )}

          {!locked && waiting.length > 0 && (
            <section className="rounded-xl border border-dashed border-border p-3">
              <p className="mb-2 text-base font-semibold">
                {t("notPlaced", { count: waiting.length })}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {waiting.map((e) => (
                  <span
                    key={e.id}
                    className="rounded-full bg-muted px-2.5 py-1 text-base"
                  >
                    {entryLabel(e)}
                  </span>
                ))}
              </div>
            </section>
          )}

          {tree && (
            <>
              <BracketTreeDesktop matches={matches} />
              <BracketTabsMobile matches={matches} />
            </>
          )}
          {!tree && <section className={cn("grid gap-2.5", (grouped || knockout) && "md:grid-cols-2")}>
            {grouped
              ? groupChunks(slots, groupSize).map((g) => (
                  <div
                    key={g.letter}
                    className="rounded-xl border border-border bg-card p-2"
                  >
                    <p className="px-1 pb-1 text-base font-bold">
                      {t("groupN", { letter: g.letter })}
                      {tooSmall.includes(g.letter) && (
                        <span className="ml-2 text-base font-semibold text-amber-700 dark:text-amber-400">
                          {t("groupNeeds", {
                            count: Math.max(2, draw.advance),
                          })}
                        </span>
                      )}
                    </p>
                    <div className="grid gap-1.5">
                      {g.indexes.map((index, i) => (
                        <SlotButton
                          key={index}
                          n={i + 1}
                          label={slotLabel(slots[index])}
                          empty={t(locked ? "emptyPlace" : "tapToPlace")}
                          drawing={hidden.has(index)}
                          selected={swapFrom === index}
                          bye={false}
                          disabled={locked}
                          onClick={() => void tapSlot(index)}
                        />
                      ))}
                    </div>
                  </div>
                ))
              : knockout
                ? pairs(slots).map(([a, b], i) => (
                    <div
                      key={a}
                      className="rounded-xl border border-border bg-card p-2"
                    >
                      <p className="px-1 pb-1 text-base font-semibold text-muted-foreground">
                        {t("matchN", { n: i + 1 })}
                      </p>
                      <div className="grid gap-1.5">
                        {[a, b].map((index) => (
                          <SlotButton
                            key={index}
                            n={index + 1}
                            label={slotLabel(slots[index])}
                            empty={t(locked ? "emptyPlace" : "tapToPlace")}
                            drawing={hidden.has(index)}
                            selected={swapFrom === index}
                            bye={slots[index] === BYE}
                            disabled={locked && !swapMode}
                            onClick={() => void tapSlot(index)}
                          />
                        ))}
                      </div>
                    </div>
                  ))
                : slots.map((value, index) => (
                    <SlotButton
                      key={index}
                      n={index + 1}
                      label={slotLabel(value)}
                      empty={t(locked ? "emptyPlace" : "tapToPlace")}
                      drawing={hidden.has(index)}
                      selected={swapFrom === index}
                      bye={false}
                      disabled={locked && !swapMode}
                      onClick={() => void tapSlot(index)}
                    />
                  ))}
          </section>}

          <div className="flex flex-wrap gap-2.5">
            {!locked && slots.some(Boolean) && (
              <Do icon={Dices} disabled={busy || saving === "saving"} onClick={() => setConfirm({ kind: "again" })}>
                {t("again")}
              </Do>
            )}
            {(!locked || knockout) && !swapMode && swapButton(t(locked ? "swapPlayers" : "swapTwo"))}
            {!locked && (
              <Do
                icon={Undo2}
                disabled={!undo.length}
                onClick={() => {
                  const prev = undo[undo.length - 1];
                  setUndo((u) => u.slice(0, -1));
                  if (prev && state?.draw) {
                    setState({ ...state, draw: { ...state.draw, slots: prev } });
                    pending.current = prev;
                    void flush();
                  }
                }}
              >
                {t("undo")}
              </Do>
            )}
            {!locked && slots.some(Boolean) && (
              <Do icon={Eraser} onClick={() => change(slots.map(() => null))}>
                {t("clearAll")}
              </Do>
            )}
            {!locked && <Do onClick={() => setChoosing(true)}>{t("changeTemplate")}</Do>}
            {locked && !state?.started && (
              <Do icon={Unlock} disabled={busy} onClick={() => setConfirm({ kind: "unlock" })}>
                {t("unlock")}
              </Do>
            )}
            {locked && slug && knockout && (
              <Go href={`/events/${slug}/bracket/${categoryId}?print=1`} icon={Printer}>
                {t("print")}
              </Go>
            )}
            {excel}
          </div>
        </>
      )}

      {(!draw || choosing) && templates?.bracket && <div className="flex">{excel}</div>}

      <Sheet
        open={sheetSlot !== null}
        onOpenChange={(open) => !open && setSheetSlot(null)}
      >
        <SheetContent
          className="gap-3"
          onOpenAutoFocus={(e) => e.preventDefault()}
        >
          <SheetHeader>
            <SheetTitle>
              {grouped && groupSize
                ? t("groupSlotTitle", {
                    letter:
                      groupChunks(slots, groupSize)[
                        Math.floor((sheetSlot ?? 0) / groupSize)
                      ]?.letter ?? "",
                    n: ((sheetSlot ?? 0) % groupSize) + 1,
                  })
                : t("slotTitle", { n: (sheetSlot ?? 0) + 1 })}
            </SheetTitle>
            <SheetDescription>{t("slotHint")}</SheetDescription>
          </SheetHeader>
          <label className="relative block">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t("search")}
              aria-label={t("search")}
              className="min-h-12 w-full rounded-lg border border-border bg-background pl-9 pr-3 text-base"
            />
          </label>
          <div className="flex gap-2">
            {knockout && (
              <button
                type="button"
                className={cn(btn, "flex-1")}
                onClick={() => {
                  if (sheetSlot !== null) change(place(slots, sheetSlot, BYE));
                  setSheetSlot(null);
                }}
              >
                {t("bye")}
              </button>
            )}
            {sheetSlot !== null && slots[sheetSlot] && (
              <button
                type="button"
                className={cn(btn, "flex-1")}
                onClick={() => {
                  change(clearSlot(slots, sheetSlot));
                  setSheetSlot(null);
                }}
              >
                {t("clearSlot")}
              </button>
            )}
          </div>
          <ul className="-mx-2 flex-1 space-y-1 overflow-y-auto px-2">
            {sheetChoices.map((e) => (
              <li key={e.id}>
                <button
                  type="button"
                  onClick={() => {
                    if (sheetSlot !== null)
                      change(place(slots, sheetSlot, e.id));
                    setSheetSlot(null);
                  }}
                  className="flex min-h-12 w-full items-center gap-3 rounded-lg border border-border bg-background px-3 text-left text-base hover:border-primary"
                >
                  {e.avatar_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={e.avatar_url}
                      alt=""
                      className="h-8 w-8 rounded-full object-cover"
                    />
                  ) : (
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-muted text-base font-bold">
                      {e.display_name.slice(0, 1)}
                    </span>
                  )}
                  <span className="flex-1">{entryLabel(e)}</span>
                </button>
              </li>
            ))}
            {sheetChoices.length === 0 && (
              <li className="rounded-lg border border-dashed border-border p-4 text-center text-base text-muted-foreground">
                {t("allPlaced")}
              </li>
            )}
          </ul>
        </SheetContent>
      </Sheet>

      {confirm && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {confirm.kind === "continueUnpaired"
                ? t("confirmContinueUnpaired", { count: unpairedCount })
                : confirm.kind === "advance"
                  ? [t("confirmAdvance"), state?.level?.some((part) => part.asks) && t("confirmUndecided")].filter(Boolean).join(" ")
                  : confirm.kind === "lock"
                    ? t("confirmLock", { matches: state?.has_matches ? 1 : 0 })
                    : confirm.kind === "unlock"
                      ? t("confirmUnlock")
                      : confirm.kind === "again"
                        ? t("confirmAgain")
                      : t("confirmRestart")}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void confirmYes()}
                className={cn(dark, "flex-1")}
              >
                {confirm.kind === "continueUnpaired"
                  ? t("continueWithout")
                  : confirm.kind === "advance"
                    ? t("advance")
                    : confirm.kind === "lock"
                      ? t("lock")
                      : confirm.kind === "unlock"
                        ? t("unlock")
                        : confirm.kind === "again"
                          ? t("again")
                        : t("restart")}
              </button>
              <button
                type="button"
                onClick={() => setConfirm(null)}
                className={cn(btn, "flex-1")}
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
      <BracketExcelDialog
        open={excelOpen}
        onOpenChange={setExcelOpen}
        categoryId={categoryId}
        categoryName={groupName || undefined}
        isLocked={Boolean(locked || state?.started)}
        onImported={load}
      />
    </div>
  );
}

function SlotButton({
  n,
  label,
  empty,
  drawing,
  selected,
  bye,
  disabled,
  onClick,
}: {
  n: number;
  label: string | null;
  empty: string;
  drawing: boolean;
  selected: boolean;
  bye: boolean;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "flex min-h-12 w-full items-center gap-3 rounded-lg border px-3 text-left text-base",
        selected
          ? "border-primary bg-primary/10 ring-2 ring-primary/40"
          : "border-border bg-background",
        !label && "border-dashed text-muted-foreground",
        bye && "italic text-muted-foreground",
        !disabled && "hover:border-primary",
      )}
    >
      <span className="w-6 shrink-0 text-right text-base tabular-nums text-muted-foreground">
        {n}
      </span>
      <span className={cn("flex-1 font-medium", drawing && "animate-pulse")}>
        {drawing ? "…" : (label ?? empty)}
      </span>
    </button>
  );
}
