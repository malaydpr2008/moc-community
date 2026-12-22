"use client";

import { FileText } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchMyInvoice, invoicePath } from "@/lib/events/invoice-api";

/** A signed-in member's own invoice for an event (FR-002). */
export function MyInvoiceButton({ slug, eventTitle }: { slug: string; eventTitle?: string }) {
  const t = useTranslations("invoice");
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const open = async () => {
    setBusy(true);
    setFailed(false);
    const res = await orOffline(fetchMyInvoice(slug));
    setBusy(false);
    if (res.ok && res.data) router.push(invoicePath(slug, res.data.token));
    else setFailed(true);
  };

  return (
    <div className="space-y-1">
      <button
        type="button"
        disabled={busy}
        onClick={() => void open()}
        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary bg-primary/10 px-4 text-left text-base font-semibold text-primary disabled:opacity-60"
      >
        <FileText className="h-5 w-5 shrink-0" aria-hidden="true" />
        {eventTitle ? t("mineFor", { event: eventTitle }) : t("mine")}
      </button>
      {failed && (
        <p role="alert" className="text-base text-rose-700 dark:text-rose-300">
          {t("mineFailed")}
        </p>
      )}
    </div>
  );
}
