"use client";

import { Check, Search, Users } from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import {
  entryChoices,
  fitsGroup,
  hasRule,
  type EntryGroup,
  type EntryPerson,
} from "@/lib/entries";
import { enterManyPeople } from "@/lib/events/api";
import { plainError } from "@/lib/connection";

/** Spec 021: tick many people and enter them into one singles group. */
export function EnterManySheet({
  open,
  onOpenChange,
  categoryId,
  groupName,
  group,
  people,
  enteredIds,
  onDone,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  categoryId: string;
  groupName: string;
  group: EntryGroup;
  people: EntryPerson[];
  enteredIds: Set<string>;
  onDone: () => void | Promise<void>;
}) {
  const t = useTranslations("enterMany");
  const hasFilter = hasRule(group);
  const [search, setSearch] = useState("");
  const [onlyFits, setOnlyFits] = useState(true);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const choices = useMemo(
    () =>
      entryChoices(people, group, enteredIds, search, hasFilter && onlyFits),
    [people, group, enteredIds, search, hasFilter, onlyFits],
  );

  const toggle = (id: string) => {
    setTicked((old) => {
      const next = new Set(old);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const allShownTicked =
    choices.length > 0 && choices.every((p) => ticked.has(p.id));
  const tickAllShown = () => {
    setTicked((old) => {
      const next = new Set(old);
      for (const p of choices) {
        if (allShownTicked) next.delete(p.id);
        else next.add(p.id);
      }
      return next;
    });
  };

  const submit = async () => {
    if (!ticked.size) return;
    setBusy(true);
    setError(null);
    const res = await enterManyPeople(categoryId, [...ticked]);
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(res.status === 403 ? t("noRights") : (plainError(res) ?? t("failed")));
      return;
    }
    const done = t("done", { added: res.data.added, already: res.data.already });
    const misfits = res.data.misfits ?? 0;
    setMessage(misfits ? `${done} ${t("misfits", { count: misfits })}` : done);
    setTicked(new Set());
    await onDone();
  };

  const close = (next: boolean) => {
    if (!next) {
      setMessage(null);
      setError(null);
      setSearch("");
      setTicked(new Set());
    }
    onOpenChange(next);
  };

  return (
    <Sheet open={open} onOpenChange={close}>
      <SheetContent
        className="gap-3"
        onOpenAutoFocus={(e) => e.preventDefault()}
      >
        <SheetHeader>
          <SheetTitle>{t("title")}</SheetTitle>
          <SheetDescription>
            {t("intro", { group: groupName })}
          </SheetDescription>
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

        {hasFilter && (
          <label className="flex min-h-12 items-center justify-between gap-3 rounded-lg border border-border px-3 text-sm">
            <span>{t("onlyFits")}</span>
            <Switch checked={onlyFits} onCheckedChange={setOnlyFits} />
          </label>
        )}

        <div className="flex items-center justify-between text-sm text-muted-foreground">
          <span>{t("shown", { count: choices.length })}</span>
          {choices.length > 0 && (
            <button
              type="button"
              onClick={tickAllShown}
              className="min-h-12 rounded-lg px-3 font-semibold text-primary hover:bg-secondary"
            >
              {allShownTicked ? t("untickAll") : t("tickAll")}
            </button>
          )}
        </div>

        <ul className="-mx-2 flex-1 space-y-1 overflow-y-auto px-2">
          {choices.map((p) => {
            const on = ticked.has(p.id);
            return (
              <li key={p.id}>
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={on}
                  onClick={() => toggle(p.id)}
                  className={`flex min-h-12 w-full items-center gap-3 rounded-lg border px-3 text-left text-sm ${
                    on
                      ? "border-primary bg-primary/10"
                      : "border-border bg-background"
                  }`}
                >
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded border ${
                      on
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border"
                    }`}
                  >
                    {on && <Check className="h-4 w-4" />}
                  </span>
                  <span className="flex-1 font-medium">{p.full_name}</span>
                  {hasFilter && !onlyFits && !fitsGroup(p, group) && (
                    <span className="text-xs text-muted-foreground">
                      {t("notFit")}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
          {choices.length === 0 && (
            <li className="rounded-lg border border-dashed border-border p-4 text-center text-sm text-muted-foreground">
              {t("nobody")}
            </li>
          )}
        </ul>

        {message && (
          <p
            role="status"
            className="rounded-lg bg-emerald-100 px-3 py-2 text-sm text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
          >
            {message}
          </p>
        )}
        {error && (
          <p
            role="alert"
            className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive"
          >
            {error}
          </p>
        )}

        <Button
          type="button"
          size="lg"
          className="min-h-12 w-full"
          disabled={!ticked.size || busy}
          onClick={() => void submit()}
        >
          <Users className="mr-2 h-4 w-4" />
          {busy ? t("saving") : t("enter", { count: ticked.size })}
        </Button>
      </SheetContent>
    </Sheet>
  );
}
