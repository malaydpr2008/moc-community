"use client";

import type {
  DrawState,
  DrawTemplateList,
  DrawTemplateOption,
} from "@moc-community/api-client";
import {
  ArrowLeft,
  ArrowLeftRight,
  Dices,
  Eraser,
  FileSpreadsheet,
  Lock,
  ListOrdered,
  Search,
  Undo2,
  Unlock,
} from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { BracketExcelDialog } from "@/components/domain/events/bracket-excel-dialog";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Link } from "@/i18n/routing";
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
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type Entry = DrawState["entries"][number];
type Confirm = {
  kind: "lock" | "unlock" | "restart" | "advance" | "continueUnpaired";
  template?: DrawTemplateOption;
} | null;

const btn =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-3 text-sm font-semibold hover:border-primary disabled:opacity-50";

/** Spec 012: choose a template, place entries (or groups), fill by seeding or lots, lock. */
export default function DrawPage() {
  const params = useParams<{ categoryId: string }>();
  const searchParams = useSearchParams();
  const categoryId = String(params?.categoryId ?? "");
  const eventSlug = searchParams.get("event") || "";
  const backHref = eventSlug ? `/work/events/${eventSlug}?tab=brackets` : "/work/events";
  const t = useTranslations("draw");
  const tExcel = useTranslations("bracketExcel");
  const locale = useLocale();

  const [state, setState] = useState<DrawState | null>(null);
  const [templates, setTemplates] = useState<DrawTemplateList | null>(null);
  const [groupName, setGroupName] = useState("");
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
    if (cat.ok && cat.data) setGroupName(pickField(locale, cat.data, "name"));
  }, [categoryId, locale, take]);

  useEffect(() => {
    void load();
  }, [load]);

  const draw = state?.draw ?? null;
  const entries = useMemo(() => state?.entries ?? [], [state]);
  const unpairedCount = state?.unpaired_count ?? 0;
  const listsHref = eventSlug ? `/work/events/${eventSlug}?tab=lists` : "/work/events";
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
    if (c.kind === "lock")
      await act(() => drawAction(categoryId, "lock"), t("lockedNotice"));
    if (c.kind === "unlock")
      await act(() => drawAction(categoryId, "unlock"), t("unlockedNotice"));
    if (c.kind === "advance")
      await act(() => drawAction(categoryId, "advance"), t("advancedNotice"));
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
  if (forbidden) {
    return (
      <Shell back={t("back")} backHref={backHref}>
        <p className="rounded-xl border border-border bg-card p-5 text-base">
          {t("forbidden")}
        </p>
      </Shell>
    );
  }

  return (
    <Shell back={t("back")} backHref={backHref}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
          <p className="text-base text-muted-foreground">
            {groupName ? `${groupName} · ` : ""}
            {t("entries", { count: entries.length })}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setExcelOpen(true)}
          className={btn}
        >
          <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
          {tExcel("button")}
        </button>
      </div>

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
            <Link
              href={listsHref}
              className="inline-flex min-h-12 items-center justify-center rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
            >
              {t("pairFirst")}
            </Link>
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
            <p className="text-sm font-medium">{t("unpairedAcknowledged")}</p>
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
          <p className="text-sm text-muted-foreground">{t("chooseHint")}</p>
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
                <span className="text-sm text-muted-foreground">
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
                  <span className="text-sm font-semibold text-amber-700 dark:text-amber-400">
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
          <section className="space-y-2 rounded-xl border border-border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-base font-bold">
                {pickField(locale, draw, "template_name")}
              </p>
              <span
                className={cn(
                  "rounded-full px-3 py-1 text-sm font-semibold",
                  locked
                    ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                    : "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200",
                )}
              >
                {locked ? t("stateLocked") : t("stateDraft")}
              </span>
            </div>
            <p className="text-sm text-muted-foreground">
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
            {locked && draw.locked_by_name && (
              <p className="text-sm">
                {t("lockedBy", { name: draw.locked_by_name })}
              </p>
            )}
            {lastFill?.how === "lots" && (
              <p className="text-sm">
                {t("lotsBy", {
                  name: lastFill.by || "—",
                  count: lastFill.order.length,
                })}
              </p>
            )}
            {!locked && (
              <p className="text-sm text-muted-foreground" aria-live="polite">
                {saving === "saving"
                  ? t("saving")
                  : saving === "saved"
                    ? t("saved")
                    : t("draftHint")}
              </p>
            )}
          </section>

          {!locked && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <button
                type="button"
                className={btn}
                disabled={busy || saving === "saving" || !waiting.length}
                onClick={() => void fill("seeding")}
              >
                <ListOrdered className="h-4 w-4" />
                {t("fillSeeding")}
              </button>
              <button
                type="button"
                className={btn}
                disabled={busy || saving === "saving" || !waiting.length}
                onClick={() => void fill("lots")}
              >
                <Dices className="h-4 w-4" />
                {t("drawLots")}
              </button>
              <button
                type="button"
                className={cn(btn, swapMode && "border-primary bg-primary/10")}
                onClick={() => {
                  setSwapMode((v) => !v);
                  setSwapFrom(null);
                }}
              >
                <ArrowLeftRight className="h-4 w-4" />
                {swapMode ? t("swapDone") : t("swap")}
              </button>
              <button
                type="button"
                className={btn}
                disabled={!undo.length}
                onClick={() => {
                  const prev = undo[undo.length - 1];
                  setUndo((u) => u.slice(0, -1));
                  if (prev && state?.draw) {
                    setState({
                      ...state,
                      draw: { ...state.draw, slots: prev },
                    });
                    pending.current = prev;
                    void flush();
                  }
                }}
              >
                <Undo2 className="h-4 w-4" />
                {t("undo")}
              </button>
              <button
                type="button"
                className={btn}
                disabled={!slots.some(Boolean)}
                onClick={() => change(slots.map(() => null))}
              >
                <Eraser className="h-4 w-4" />
                {t("clearAll")}
              </button>
              <button
                type="button"
                className={btn}
                onClick={() => setChoosing(true)}
              >
                {t("changeTemplate")}
              </button>
            </div>
          )}

          {locked && (
            <div className="grid grid-cols-2 gap-2">
              {knockout && (
                <button
                  type="button"
                  className={cn(
                    btn,
                    swapMode && "border-primary bg-primary/10",
                  )}
                  onClick={() => {
                    setSwapMode((v) => !v);
                    setSwapFrom(null);
                  }}
                >
                  <ArrowLeftRight className="h-4 w-4" />
                  {swapMode ? t("swapDone") : t("swapPlayers")}
                </button>
              )}
              {!state?.started && (
                <button
                  type="button"
                  className={btn}
                  disabled={busy}
                  onClick={() => setConfirm({ kind: "unlock" })}
                >
                  <Unlock className="h-4 w-4" />
                  {t("unlock")}
                </button>
              )}
            </div>
          )}
          {swapMode && (
            <p className="text-sm font-semibold text-primary">
              {swapFrom === null ? t("swapPickFirst") : t("swapPickSecond")}
            </p>
          )}
          {locked && state?.started && !grouped && (
            <p className="text-sm text-muted-foreground">{t("startedHint")}</p>
          )}
          {locked && grouped && (
            <section className="space-y-2 rounded-xl border border-border bg-card p-4">
              <p className="text-base font-semibold">
                {state?.knockout_filled
                  ? t("knockoutReady")
                  : state?.groups_done
                    ? t("groupsDone")
                    : t("groupsPlaying")}
              </p>
              {state?.groups_done && !state?.knockout_filled && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => setConfirm({ kind: "advance" })}
                  className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50"
                >
                  {t("advance")}
                </button>
              )}
            </section>
          )}

          {!locked && waiting.length > 0 && (
            <section className="rounded-xl border border-dashed border-border p-3">
              <p className="mb-2 text-sm font-semibold">
                {t("notPlaced", { count: waiting.length })}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {waiting.map((e) => (
                  <span
                    key={e.id}
                    className="rounded-full bg-muted px-2.5 py-1 text-sm"
                  >
                    {entryLabel(e)}
                  </span>
                ))}
              </div>
            </section>
          )}

          <section className="space-y-2">
            {grouped
              ? groupChunks(slots, groupSize).map((g) => (
                  <div
                    key={g.letter}
                    className="rounded-xl border border-border bg-card p-2"
                  >
                    <p className="px-1 pb-1 text-sm font-bold">
                      {t("groupN", { letter: g.letter })}
                      {tooSmall.includes(g.letter) && (
                        <span className="ml-2 text-sm font-semibold text-amber-700 dark:text-amber-400">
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
                          empty={t("tapToPlace")}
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
                      <p className="px-1 pb-1 text-xs font-semibold uppercase text-muted-foreground">
                        {t("matchN", { n: i + 1 })}
                      </p>
                      <div className="grid gap-1.5">
                        {[a, b].map((index) => (
                          <SlotButton
                            key={index}
                            n={index + 1}
                            label={slotLabel(slots[index])}
                            empty={t("tapToPlace")}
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
                      empty={t("tapToPlace")}
                      drawing={hidden.has(index)}
                      selected={swapFrom === index}
                      bye={false}
                      disabled={locked && !swapMode}
                      onClick={() => void tapSlot(index)}
                    />
                  ))}
          </section>

          {!locked && (
            <div className="sticky bottom-16 z-10 space-y-1 rounded-xl border border-border bg-card/95 p-3 backdrop-blur">
              {emptyStops > 0 && (
                <p className="text-sm">
                  {t("emptyLeft", { count: blockers.empty })}
                </p>
              )}
              {grouped && blockers.empty > 0 && tooSmall.length === 0 && (
                <p className="text-sm text-muted-foreground">
                  {t("groupEmptyOk", { count: blockers.empty })}
                </p>
              )}
              {blockers.twoByes.length > 0 && (
                <p className="text-sm text-destructive">
                  {t("twoByes", { matches: blockers.twoByes.join(", ") })}
                </p>
              )}
              {(grouped || blockers.empty === 0) && waiting.length > 0 && (
                <p className="text-sm text-amber-700 dark:text-amber-400">
                  {t("leftOut", { count: waiting.length })}
                </p>
              )}
              <button
                type="button"
                disabled={
                  busy ||
                  saving === "saving" ||
                  emptyStops > 0 ||
                  tooSmall.length > 0 ||
                  blockers.twoByes.length > 0
                }
                onClick={() =>
                  setConfirm({
                    kind: unpairedCount > 0 && !unpairedAck ? "continueUnpaired" : "lock",
                  })
                }
                className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50"
              >
                <Lock className="h-4 w-4" />
                {t("lock")}
              </button>
            </div>
          )}

          {locked && (
            <Link
              href={backHref}
              className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground"
            >
              {t("toMatches")}
            </Link>
          )}
        </>
      )}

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
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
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
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-muted text-sm font-bold">
                      {e.display_name.slice(0, 1)}
                    </span>
                  )}
                  <span className="flex-1">{entryLabel(e)}</span>
                </button>
              </li>
            ))}
            {sheetChoices.length === 0 && (
              <li className="rounded-lg border border-dashed border-border p-4 text-center text-sm text-muted-foreground">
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
                  ? t("confirmAdvance")
                  : confirm.kind === "lock"
                    ? t("confirmLock", { matches: state?.has_matches ? 1 : 0 })
                    : confirm.kind === "unlock"
                      ? t("confirmUnlock")
                      : t("confirmRestart")}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void confirmYes()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 font-bold text-primary-foreground"
              >
                {confirm.kind === "continueUnpaired"
                  ? t("continueWithout")
                  : confirm.kind === "advance"
                    ? t("advance")
                    : confirm.kind === "lock"
                      ? t("lock")
                      : confirm.kind === "unlock"
                        ? t("unlock")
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
    </Shell>
  );
}

function Shell({
  back,
  backHref = "/work/events",
  children,
}: {
  back: string;
  backHref?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto max-w-3xl space-y-4 pb-8">
      <Link
        href={backHref}
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {back}
      </Link>
      {children}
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
      <span className="w-6 shrink-0 text-right text-xs tabular-nums text-muted-foreground">
        {n}
      </span>
      <span className={cn("flex-1 font-medium", drawing && "animate-pulse")}>
        {drawing ? "…" : (label ?? empty)}
      </span>
    </button>
  );
}
