import type { Invoice, InvoiceEvent } from "@moc-community/api-client";
import type { useTranslations } from "next-intl";

import { invoicePath } from "@/lib/events/invoice-api";
import { amountText, inLang } from "@/lib/events/invoice-labels";
import { shareMessage } from "@/lib/share-text";
import { type SiteInfo, sitePlatformLine } from "@/lib/site/shared";

/** The link everyone can open, once the entry is on the public list. */
export function publicInvoicePath(slug: string, invoice: Invoice): string | null {
  if (invoice.state === "WAITING" || invoice.state === "CANCELLED") return null;
  if (invoice.registration_id) return invoicePath(slug, { teamEntryId: invoice.registration_id });
  return invoice.person_number ? invoicePath(slug, { personNumber: invoice.person_number }) : null;
}

/** Spec 036: name, games, amount, the platform line and the link. Nothing private is in it. */
export function invoiceShareText({
  t,
  locale,
  site,
  invoice,
  event,
}: {
  t: ReturnType<typeof useTranslations<"invoice">>;
  locale: string;
  site: SiteInfo;
  invoice: Invoice;
  event: InvoiceEvent;
}): string {
  const lang = locale === "hi" ? "hi" : "en";
  const path = publicInvoicePath(event.slug, invoice);
  const open = invoice.state === "OPEN";
  return shareMessage({
    title: t("shareText", {
      event: inLang(lang, event.title, event.title_hi),
      name: inLang(lang, invoice.name, invoice.name_hi),
      number: invoice.number,
      amount: open
        ? t("amountOpen")
        : amountText(lang, { amount: invoice.total, isOpen: false }),
      games: invoice.lines.map((l) => inLang(lang, l.module_name, l.module_name_hi)).join(", "),
    }),
    line: sitePlatformLine(site, locale),
    url: path ? `${window.location.origin}${locale === "hi" ? "/hi" : ""}${path}` : "",
  });
}
