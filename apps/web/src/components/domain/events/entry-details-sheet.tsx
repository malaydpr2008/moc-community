"use client";

import type { EntryForm } from "@moc-community/api-client";
import { ChevronDown } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { BUTTON, DARK, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { LoadingBox } from "@/components/ui/loading-box";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { orOffline } from "@/lib/connection";
import { personChange, personProblem, typedFrom, type TypedPerson } from "@/lib/events/entry-form";
import { directEditParticipantRow, fetchEntryForm, type PatchedAdminDirectEdit } from "@/lib/events/sheet-api";
import { cn } from "@/lib/utils";

const FIELD = cn(INPUT, "min-h-12");
const GENDERS = ["MALE", "FEMALE", "OTHER"] as const;

/** Name, village and the rest of everybody in one entry, corrected where the entry stands (spec 070). */
export function EntryDetailsSheet({
  slug,
  entryId,
  villages,
  onClose,
  onSaved,
}: {
  slug: string;
  entryId: string;
  /** Villages that are written already, so that one village keeps one spelling. */
  villages: readonly string[];
  onClose: () => void;
  onSaved: (name: string, notes: string) => void;
}) {
  const t = useTranslations("entryForm");
  const replyError = useReplyError();
  const [form, setForm] = React.useState<EntryForm | null>(null);
  const [typed, setTyped] = React.useState<TypedPerson[]>([]);
  const [notes, setNotes] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const list = React.useId();

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchEntryForm(slug, entryId));
    if (!res.ok || !res.data) return setProblem(t(res.status === 0 ? "offline" : "loadFailed"));
    setForm(res.data);
    setTyped(res.data.people.map(typedFrom));
    setNotes(res.data.notes);
  }, [slug, entryId, t]);
  React.useEffect(() => void load(), [load]);

  const write = (i: number, key: keyof TypedPerson, value: string) => {
    setProblem(null);
    setTyped((old) => old.map((p, n) => (n === i ? { ...p, [key]: value } : p)));
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form || busy) return;
    const wrong = typed.map(personProblem).find(Boolean);
    if (wrong) return setProblem(t(`wrong.${wrong}`));
    const saves: PatchedAdminDirectEdit[] = form.people.flatMap((p, i) => personChange(p, typed[i]!) ?? []);
    if (notes.trim() !== form.notes.trim()) {
      const first = saves[0] ?? {};
      saves[0] = { ...first, notes: notes.trim(), shown: { ...first.shown, notes: form.notes } };
    }
    if (!saves.length) return onClose();
    setBusy(true);
    setProblem(null);
    for (const [done, change] of saves.entries()) {
      const res = await orOffline(directEditParticipantRow(slug, entryId, change));
      if (res.ok) continue;
      setBusy(false);
      const changed = res.errorBody?.code === "changed_meanwhile";
      // What was saved, or changed by somebody else, must be on the form before the next try.
      if (changed || done > 0) await load();
      return setProblem(changed ? t("changed") : res.status === 0 ? t("offline") : replyError(res, t("failed")));
    }
    setBusy(false);
    onSaved(typed.length === 1 ? typed[0]!.full_name.trim() : form.display_name, notes.trim());
  };

  const several = (form?.people.length ?? 0) > 1;
  const label = "block pb-1 text-base font-semibold";

  return (
    <Sheet open onOpenChange={(open) => !open && !busy && onClose()}>
      <SheetContent className="block overflow-y-auto overscroll-contain p-4 pb-10">
        <SheetHeader className="min-h-12 pr-14">
          <SheetTitle className="font-heading text-xl">{t("title")}</SheetTitle>
          <SheetDescription className="break-words">{form?.display_name ?? ""}</SheetDescription>
        </SheetHeader>
        {!form ? (
          problem ? (
            <div role="alert" className={cn(PROBLEM, "mt-4 space-y-2")}>
              <p>{problem}</p>
              <button
                type="button"
                onClick={() => {
                  setProblem(null);
                  void load();
                }}
                className={cn(BUTTON, LINE, "w-full text-foreground")}
              >
                {t("again")}
              </button>
            </div>
          ) : (
            <LoadingBox className="mt-4 h-72 rounded-xl bg-secondary" />
          )
        ) : (
          <form onSubmit={(e) => void save(e)} className="space-y-5 pt-4" noValidate>
            <datalist id={list}>
              {villages.map((v) => (
                <option key={v} value={v} />
              ))}
            </datalist>
            {form.people.map((person, i) => {
              const p = typed[i]!;
              const field = (key: keyof TypedPerson, more: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
                <label className="block">
                  <span className={label}>{t(key)}</span>
                  <input value={p[key]} onChange={(e) => write(i, key, e.target.value)} autoComplete="off" className={FIELD} {...more} />
                </label>
              );
              return (
                <fieldset key={person.team_member_id ?? person.member_id ?? i} className={cn("space-y-3", several && "rounded-xl border border-border p-3")}>
                  {several && <legend className="px-1 font-bold">{t("person", { n: i + 1 })}</legend>}
                  {field("full_name", { maxLength: 150 })}
                  {field("village_unit", { maxLength: 120, list })}
                  <details className="group">
                    <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 font-semibold text-primary [&::-webkit-details-marker]:hidden">
                      <span className="flex-1">{t("more")}</span>
                      <ChevronDown className="h-5 w-5 transition-transform group-open:rotate-180" aria-hidden="true" />
                    </summary>
                    <div className="space-y-3 pt-1">
                      <p className="text-muted-foreground">{t("private")}</p>
                      {field("phone", { type: "tel", inputMode: "tel", maxLength: 40 })}
                      {!person.has_birth_date && field("approx_age", { inputMode: "numeric", maxLength: 3 })}
                      <label className="block">
                        <span className={label}>{t("gender")}</span>
                        <select value={p.gender} onChange={(e) => write(i, "gender", e.target.value)} className={FIELD}>
                          <option value="">{t("notSaid")}</option>
                          {GENDERS.map((g) => (
                            <option key={g} value={g}>
                              {t(`genders.${g}`)}
                            </option>
                          ))}
                          {p.gender && !(GENDERS as readonly string[]).includes(p.gender) && <option value={p.gender}>{t("notSaid")}</option>}
                        </select>
                      </label>
                      {field("full_name_hi", { maxLength: 150 })}
                      {field("village_unit_hi", { maxLength: 120 })}
                    </div>
                  </details>
                </fieldset>
              );
            })}
            <label className="block">
              <span className={label}>{t("notes")}</span>
              <textarea value={notes} maxLength={500} rows={2} onChange={(e) => setNotes(e.target.value)} className={cn(FIELD, "py-2.5")} />
            </label>
            {problem && (
              <p role="alert" className={PROBLEM}>
                {problem}
              </p>
            )}
            <div className="grid grid-cols-2 gap-2">
              <button type="submit" disabled={busy} className={cn(BUTTON, DARK)}>
                {t(busy ? "saving" : "save")}
              </button>
              <button type="button" disabled={busy} onClick={onClose} className={cn(BUTTON, LINE)}>
                {t("cancel")}
              </button>
            </div>
          </form>
        )}
      </SheetContent>
    </Sheet>
  );
}
