"use client";

import type { Invoice } from "@moc-community/api-client";
import { Camera } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { orOffline } from "@/lib/connection";
import { compressReceiptImage, isAllowedReceiptImageType } from "@/lib/events/image-compress";
import { sendInvoicePhoto } from "@/lib/events/invoice-api";
import { rupees } from "@/lib/events/invoice-labels";

const KNOWN = new Set(["photo_waiting", "already_paid", "cash_at_venue"]);

/** Spec 033 (FR-003): for people who already paid a coordinator. The site only keeps the record. */
export function InvoicePhoto({
  token,
  invoice,
  onSent,
}: {
  token: string;
  invoice: Invoice;
  onSent: () => void;
}) {
  const t = useTranslations("invoicePhoto");
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [image, setImage] = useState<File | null>(null);
  const [shown, setShown] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!image) return setShown(null);
    const url = URL.createObjectURL(image);
    setShown(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  const mode = invoice.event?.payment_mode;
  if (!mode || mode === "CASH_AT_VENUE") return null;
  if (invoice.photo_state === "WAITING") {
    return (
      <p
        role="status"
        data-testid="photo-waiting"
        className="rounded-xl border border-sky-300 bg-sky-50 p-4 text-base font-semibold text-sky-950 print:hidden dark:border-sky-800 dark:bg-sky-950/40 dark:text-sky-100"
      >
        {t("waiting")}
      </p>
    );
  }
  if (invoice.balance_due <= 0 || invoice.state === "WAITING" || invoice.state === "CANCELLED") {
    return null;
  }

  const choose = async (file: File | undefined) => {
    setError(null);
    if (!file) return;
    if (!isAllowedReceiptImageType(file.type)) return setError(t("error.type"));
    setBusy(true);
    try {
      setImage(await compressReceiptImage(file));
    } catch (err) {
      const tooBig = err instanceof Error && err.message === "file_too_large";
      setError(t(tooBig ? "error.size" : "error.read"));
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const send = async () => {
    if (!image) return;
    setBusy(true);
    setError(null);
    const res = await orOffline(sendInvoicePhoto(token, image, note.trim()));
    setBusy(false);
    if (res.ok) {
      setImage(null);
      onSent();
      return;
    }
    const code = String(res.errorBody?.code ?? "");
    if (KNOWN.has(code)) onSent();
    setError(
      t(
        KNOWN.has(code)
          ? `error.${code}`
          : res.status === 0
            ? "error.offline"
            : res.status === 429
              ? "error.busy"
              : "error.failed",
      ),
    );
  };

  return (
    <section
      data-testid="invoice-photo"
      className="space-y-3 rounded-2xl border border-border bg-card p-4 print:hidden"
    >
      <h2 className="font-heading text-lg font-bold">{t("title")}</h2>
      {invoice.photo_state === "REFUSED" && (
        <p
          role="alert"
          className="break-words rounded-xl border border-amber-400 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <strong>{t("refused")}</strong> {invoice.photo_note}
        </p>
      )}
      <p className="text-base text-muted-foreground">
        {t("hint", { amount: rupees(invoice.balance_due) })}
      </p>
      {shown && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={shown} alt={t("chosen")} className="max-h-72 rounded-lg border border-border" />
      )}
      <label className="inline-flex min-h-12 w-full cursor-pointer items-center justify-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold focus-within:ring-2 focus-within:ring-primary">
        <Camera className="h-5 w-5" aria-hidden="true" />
        {t(image ? "change" : "choose")}
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          onChange={(e) => void choose(e.target.files?.[0])}
        />
      </label>
      {image && (
        <>
          <label className="block space-y-1">
            <span className="text-base font-medium">{t("note")}</span>
            <input
              type="text"
              maxLength={100}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>
          <button
            type="button"
            disabled={busy}
            onClick={() => void send()}
            className="min-h-12 w-full rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-60"
          >
            {t(busy ? "sending" : "send")}
          </button>
        </>
      )}
      {error && (
        <p role="alert" className="text-base font-medium text-rose-700 dark:text-rose-300">
          {error}
        </p>
      )}
    </section>
  );
}
