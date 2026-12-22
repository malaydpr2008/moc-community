"use client";

import type { StaffInvoice } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { orOffline } from "@/lib/connection";
import { markInvoicesPaid, undoInvoicePaid } from "@/lib/events/invoice-api";
import { rupees } from "@/lib/events/invoice-labels";

const INPUT = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";

/** Staff note that the money came, with the number of the organizer's own paper receipt. */
export function MarkPaidForm({
  slug,
  invoices,
  onDone,
  onCancel,
}: {
  slug: string;
  invoices: StaffInvoice[];
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const t = useTranslations("markPaid");
  const [paidBy, setPaidBy] = useState<"CASH" | "ONLINE">("CASH");
  const [receipt, setReceipt] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const amount = invoices.reduce((sum, i) => sum + i.balance_due, 0);

  const save = async () => {
    setBusy(true);
    setError(null);
    const res = await orOffline(
      markInvoicesPaid(slug, {
        numbers: invoices.map((i) => i.number),
        paid_by: paidBy,
        paper_receipt_number: receipt.trim(),
        note: note.trim(),
      }),
    );
    setBusy(false);
    if (res.ok && res.data) onDone(t("saved", { amount: rupees(res.data.amount) }));
    else setError(t(res.status === 403 ? "denied" : "failed"));
  };

  return (
    <div className="space-y-3 rounded-xl border-2 border-primary bg-card p-4">
      <p className="text-lg font-bold">
        {t("title", { count: invoices.length, amount: rupees(amount) })}
      </p>
      <div className="grid grid-cols-2 gap-2">
        {(["CASH", "ONLINE"] as const).map((way) => (
          <button
            key={way}
            type="button"
            aria-pressed={paidBy === way}
            onClick={() => setPaidBy(way)}
            className={`min-h-12 rounded-lg border px-3 text-base font-semibold ${
              paidBy === way ? "border-primary bg-primary/10 text-primary" : "border-border"
            }`}
          >
            {t(`way.${way}`)}
          </button>
        ))}
      </div>
      <label className="block space-y-1">
        <span className="text-base font-medium">{t("receipt")}</span>
        <input
          value={receipt}
          maxLength={40}
          onChange={(e) => setReceipt(e.target.value)}
          className={INPUT}
        />
      </label>
      <label className="block space-y-1">
        <span className="text-base font-medium">{t("note")}</span>
        <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} className={INPUT} />
      </label>
      {error && (
        <p role="alert" className="text-base font-semibold text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => void save()}
          className="min-h-12 flex-1 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-60"
        >
          {busy ? t("saving") : t("confirm", { amount: rupees(amount) })}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
        >
          {t("cancel")}
        </button>
      </div>
    </div>
  );
}

export function UndoPaidForm({
  slug,
  number,
  onDone,
  onCancel,
}: {
  slug: string;
  number: string;
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const t = useTranslations("markPaid");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const undo = async () => {
    setBusy(true);
    setError(null);
    const res = await orOffline(undoInvoicePaid(slug, { number, reason: reason.trim() }));
    setBusy(false);
    if (res.ok && res.data) onDone(t("undone", { amount: rupees(res.data.amount) }));
    else if (res.status === 403) setError(t("undoDenied"));
    else setError(t(res.errorBody?.code === "nothing_to_undo" ? "undoPhoto" : "failed"));
  };

  return (
    <div className="space-y-3 rounded-lg bg-muted/50 p-3">
      <label className="block space-y-1">
        <span className="text-base font-medium">{t("reason")}</span>
        <input
          value={reason}
          maxLength={300}
          onChange={(e) => setReason(e.target.value)}
          className={INPUT}
        />
      </label>
      {error && (
        <p role="alert" className="text-base font-semibold text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy || !reason.trim()}
          onClick={() => void undo()}
          className="min-h-12 rounded-lg border border-rose-700 px-4 text-base font-bold text-rose-700 disabled:opacity-60 dark:text-rose-300"
        >
          {t("undoConfirm")}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
        >
          {t("cancel")}
        </button>
      </div>
    </div>
  );
}
