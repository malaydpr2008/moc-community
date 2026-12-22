"use client";

import type { EventPerson, FeeWaiverStaffReasonEnum } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import { useState } from "react";

const BUTTON =
  "inline-flex min-h-12 items-center justify-center rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary disabled:opacity-60";
const MAIN =
  "inline-flex min-h-12 items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-60";
const REASONS: FeeWaiverStaffReasonEnum[] = ["STUDIES", "ACHIEVEMENT", "OTHER"];

/**
 * Spec 035: frees a person from every fee of the event, with the reason. Staff only, and never on
 * paper: the invoice and the cash sheet only say "No fee".
 */
export function FeeWaiverBox({
  person,
  canFree,
  busy,
  onGive,
  onTakeBack,
}: {
  person: EventPerson;
  canFree: boolean;
  busy: boolean;
  onGive: (reason: FeeWaiverStaffReasonEnum, note: string) => Promise<boolean>;
  onTakeBack: () => Promise<boolean>;
}) {
  const t = useTranslations("eventPeople.waiver");
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<FeeWaiverStaffReasonEnum | "">("");
  const [note, setNote] = useState("");
  const given = person.waivers;
  const direct = given.some((w) => w.reason !== "NOMINATION");
  if (given.length === 0 && !canFree) return null;

  const close = () => {
    setOpen(false);
    setReason("");
    setNote("");
  };
  const finish = async (done: Promise<boolean>) => {
    if (await done) close();
  };

  return (
    <div className="space-y-3 border-t border-border pt-2 text-base print:hidden">
      {given.map((w, i) => (
        <p key={i} className="break-words">
          {t("because")} <strong>{t(`reason.${w.reason}`)}</strong>
          {w.note ? `: ${w.note}` : ""}
        </p>
      ))}
      {canFree && given.length > 0 && !direct && (
        <p className="text-muted-foreground">{t("fromNomination")}</p>
      )}

      {canFree && !open && (given.length === 0 || direct) && (
        <button type="button" disabled={busy} onClick={() => setOpen(true)} className={BUTTON}>
          {t(direct ? "takeBack" : "give")}
        </button>
      )}

      {canFree && open && direct && (
        <div role="alert" className="space-y-3 rounded-lg bg-muted/50 p-3">
          <p className="font-semibold">{t(given.length > 1 ? "askTakeBackStays" : "askTakeBack")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => void finish(onTakeBack())} className={MAIN}>
              {t("yesTakeBack")}
            </button>
            <button type="button" disabled={busy} onClick={close} className={BUTTON}>
              {t("cancel")}
            </button>
          </div>
        </div>
      )}

      {canFree && open && !direct && (
        <form
          className="space-y-3 rounded-lg bg-muted/50 p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (reason) void finish(onGive(reason, note.trim()));
          }}
        >
          <fieldset className="space-y-1">
            <legend className="font-semibold">{t("why")}</legend>
            {REASONS.map((r) => (
              <label key={r} className="flex min-h-12 items-center gap-3">
                <input
                  type="radio"
                  name={`why-${person.member_id}`}
                  checked={reason === r}
                  onChange={() => setReason(r)}
                  className="h-6 w-6 shrink-0"
                />
                {t(`reason.${r}`)}
              </label>
            ))}
          </fieldset>
          {reason === "OTHER" && (
            <label className="block space-y-1">
              <span className="font-medium">{t("note")}</span>
              <input
                type="text"
                required
                maxLength={120}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
          )}
          <p className="text-muted-foreground">{t("allGames")}</p>
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={busy || !reason || (reason === "OTHER" && !note.trim())}
              className={MAIN}
            >
              {t("save")}
            </button>
            <button type="button" disabled={busy} onClick={close} className={BUTTON}>
              {t("cancel")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
