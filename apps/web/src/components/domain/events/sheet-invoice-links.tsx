"use client";

import { FileText } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Link } from "@/i18n/routing";
import { type InvoiceOf, invoicePath } from "@/lib/events/invoice-api";
import type { ParticipantSheetRow } from "@/lib/events/sheet-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/**
 * Spec 036 (FR-002): the invoice of everyone on the list, without signing in. One person or a pair
 * have a link each; a larger team has the team's invoice, and with `all` each player's too.
 */
export function SheetInvoiceLinks({
  slug,
  row,
  all = false,
  className,
}: {
  slug: string;
  row: ParticipantSheetRow;
  all?: boolean;
  className?: string;
}) {
  const t = useTranslations("participantSheet");
  const locale = useLocale();
  const people = row.members.filter((m) => m.person_number);
  if (row.status === "WITHDRAWN" || row.status === "DISQUALIFIED" || people.length === 0) return null;
  const isTeam = row.members.length > 2;

  const link = (key: string, of: InvoiceOf, text: string, label?: string) => (
    <Link
      key={key}
      href={invoicePath(slug, of)}
      prefetch={false}
      aria-label={label}
      className="inline-flex min-h-12 max-w-full items-center gap-2 rounded-lg border border-border bg-card px-3 text-base font-semibold text-primary hover:border-primary"
    >
      <FileText className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 break-words">{text}</span>
    </Link>
  );

  return (
    <div className={cn("flex flex-wrap gap-2", className)}>
      {isTeam && link("team", { teamEntryId: row.registration_id }, t("teamInvoice"))}
      {(!isTeam || all) &&
        people.map((m) => {
          const name = pickField(locale, m, "display_name");
          return link(
            m.person_number,
            { personNumber: m.person_number },
            row.members.length === 1
              ? t("invoice")
              : `${t("invoiceOf", { name })}${isTeam ? ` · ${m.person_number}` : ""}`,
            t("invoiceOf", { name }),
          );
        })}
    </div>
  );
}
