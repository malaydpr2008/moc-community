import type { Invoice, InvoiceEvent, InvoiceStateEnum } from "@moc-community/api-client";

import { DocumentHeader } from "@/components/domain/events/document-header";
import { COMMUNITY_TIME_ZONE, formatDateRange } from "@/lib/events/dates";
import {
  cashNote,
  inLang,
  rupees,
  word,
  type DocumentLang,
} from "@/lib/events/invoice-labels";
import { cn } from "@/lib/utils";

type Lang = { lang: DocumentLang };

function madeOn(iso: string, locale: "en" | "hi"): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: COMMUNITY_TIME_ZONE,
  }).format(date);
}

function StateText({ state, lang }: Lang & { state: InvoiceStateEnum }) {
  return (
    <span
      className={cn(
        "font-semibold",
        state === "PAID" && "text-emerald-800",
        state === "NOT_PAID" && "text-amber-900",
        state === "CANCELLED" && "text-rose-800",
      )}
    >
      {word(lang, `state${state}`)}
    </span>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap gap-x-2">
      <dt className="text-stone-600">{label}:</dt>
      <dd className="min-w-0 break-words font-semibold">{children}</dd>
    </div>
  );
}

function Totals({ invoice, lang }: Lang & { invoice: Pick<Invoice, "total" | "paid_amount" | "balance_due"> }) {
  return (
    <dl className="ml-auto w-full max-w-xs space-y-1 text-base">
      <div className="flex justify-between gap-4">
        <dt>{word(lang, "total")}</dt>
        <dd className="font-bold tabular-nums">{rupees(invoice.total)}</dd>
      </div>
      {invoice.paid_amount > 0 && (
        <div className="flex justify-between gap-4">
          <dt>{word(lang, "paidSoFar")}</dt>
          <dd className="font-bold tabular-nums">{rupees(invoice.paid_amount)}</dd>
        </div>
      )}
      <div className="flex justify-between gap-4 border-t border-stone-400 pt-1 text-lg">
        <dt className="font-bold">{word(lang, "toPay")}</dt>
        <dd className="font-extrabold tabular-nums">{rupees(invoice.balance_due)}</dd>
      </div>
    </dl>
  );
}

function Players({ players, lang }: Lang & { players: Invoice["players"] }) {
  return (
    <ol className="space-y-1">
      {players.map((p, i) => (
        <li key={`${p.name}-${i}`} className="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-stone-200 py-1 last:border-0">
          <span className="min-w-0 break-words">
            {i + 1}. {inLang(lang, p.name, p.name_hi)}
            {p.captain && <span className="text-stone-600"> ({word(lang, "captain")})</span>}
          </span>
          <span className="whitespace-nowrap tabular-nums">
            {p.amount > 0 ? `${rupees(p.amount)} · ` : ""}
            <StateText state={p.state} lang={lang} />
          </span>
        </li>
      ))}
    </ol>
  );
}

const titleOf = (invoice: Invoice, lang: DocumentLang) =>
  invoice.kind === "TEAM"
    ? word(lang, "teamInvoice")
    : invoice.total > 0
      ? word(lang, "invoice")
      : word(lang, "entrySlip");

/**
 * Spec 032: one invoice, the same on the phone and on paper: who, what, how much, and where to pay.
 * The lower part stays with the person who takes the cash. Nothing private is in the answer.
 */
export function InvoiceCard({
  invoice,
  event,
  lang,
  renderTeamLink,
  className,
}: Lang & {
  invoice: Invoice;
  event: InvoiceEvent;
  /** On the private page, a button that opens the team's own invoice. */
  renderTeamLink?: (token: string) => React.ReactNode;
  className?: string;
}) {
  const organizer = { en: event.organizer_name, hi: event.organizer_name_hi };
  const isTeam = invoice.kind === "TEAM";
  const name = inLang(lang, invoice.name, invoice.name_hi);
  const village = inLang(lang, invoice.village_unit, invoice.village_unit_hi);
  const when = inLang(
    lang,
    formatDateRange("en", event.start_date, event.end_date),
    formatDateRange("hi", event.start_date, event.end_date),
  );
  const venue = inLang(lang, event.venue, event.venue_hi);
  const note = inLang(lang, event.fee_instructions, event.fee_instructions_hi);
  const owes = invoice.balance_due > 0;

  return (
    <article
      data-invoice={invoice.number}
      className={cn(
        "space-y-4 rounded-2xl border border-stone-300 bg-white p-4 text-base text-stone-950 sm:p-6",
        "print:break-inside-avoid print:rounded-none print:border-0 print:p-0",
        className,
      )}
    >
      <header className="border-b-2 border-stone-900 pb-3 text-center">
        <DocumentHeader organizer={organizer} lang={lang} />
        <p className="break-words font-bold">{inLang(lang, event.title, event.title_hi)}</p>
        <p className="text-stone-700">{[when, venue].filter(Boolean).join(" · ")}</p>
      </header>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 className="text-xl font-extrabold">{titleOf(invoice, lang)}</h2>
        <p className="text-lg">
          <StateText state={invoice.state} lang={lang} />
        </p>
      </div>

      <dl className="grid gap-x-6 gap-y-1 sm:grid-cols-2 print:grid-cols-2">
        <Row label={word(lang, "number")}>
          <span className="font-mono text-lg">{invoice.number}</span>
        </Row>
        <Row label={word(lang, "date")}>
          {inLang(lang, madeOn(invoice.created_at, "en"), madeOn(invoice.created_at, "hi"))}
        </Row>
        <Row label={word(lang, isTeam ? "team" : "name")}>{name}</Row>
        {village && <Row label={word(lang, "village")}>{village}</Row>}
        {isTeam && invoice.captain_name && (
          <Row label={word(lang, "captain")}>{invoice.captain_name}</Row>
        )}
      </dl>

      <ul className="divide-y divide-stone-300 border-y border-stone-400">
        {invoice.lines.map((line, i) => (
          <li key={i} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2">
            <div className="min-w-0 flex-1">
              <p className="break-words font-bold">
                {inLang(lang, line.module_name, line.module_name_hi)}
              </p>
              <p className="break-words text-stone-700">
                {line.groups.map((g) => inLang(lang, g.name, g.name_hi)).join(", ")}
                {!isTeam && line.team_name ? ` · ${line.team_name}` : ""}
              </p>
              {line.looking_for && (
                <p className="text-stone-700">
                  {word(lang, line.looking_for === "TEAM" ? "lookingTeam" : "lookingPartner")}
                </p>
              )}
              {line.fee_changed && <p className="text-stone-700">{word(lang, "feeChanged")}</p>}
            </div>
            <div className="text-right">
              <p className="font-bold tabular-nums">
                {line.amount > 0 ? rupees(line.amount) : word(lang, "free")}
              </p>
              {line.amount > 0 && <StateText state={line.state} lang={lang} />}
            </div>
          </li>
        ))}
      </ul>

      {isTeam && <Players players={invoice.players} lang={lang} />}
      {invoice.total > 0 && <Totals invoice={invoice} lang={lang} />}

      {invoice.teams.length > 0 && (
        <section className="space-y-3 rounded-xl border border-stone-300 p-3">
          {invoice.teams.map((team, i) => (
            <div key={i} className="space-y-2">
              <p className="break-words font-bold">
                {inLang(lang, team.name, team.name_hi)} ·{" "}
                {inLang(lang, team.module_name, team.module_name_hi)}
              </p>
              {/* The whole team is on its own invoice; here only its total, not a second list. */}
              {team.token ? (
                <p>
                  {word(lang, "players")}: {team.players.length} · {word(lang, "total")}:{" "}
                  <strong className="tabular-nums">{rupees(team.total)}</strong>
                  {team.balance_due !== team.total && (
                    <>
                      {" "}
                      · {word(lang, "toPay")}:{" "}
                      <strong className="tabular-nums">{rupees(team.balance_due)}</strong>
                    </>
                  )}
                </p>
              ) : (
                <>
                  <Players players={team.players} lang={lang} />
                  <Totals invoice={team} lang={lang} />
                </>
              )}
              {team.token && renderTeamLink?.(team.token)}
            </div>
          ))}
          <p className="text-stone-700">{word(lang, "teamNote")}</p>
        </section>
      )}

      <footer className="space-y-1 border-t border-stone-400 pt-3">
        {invoice.state === "WAITING" && <p className="font-semibold">{word(lang, "waitingNote")}</p>}
        {owes && event.payment_mode !== "PAYMENT_PHOTO" && (
          <p className="font-semibold">{cashNote(lang, organizer)}</p>
        )}
        {owes && note && <p className="whitespace-pre-line break-words">{note}</p>}
        {owes && invoice.state !== "WAITING" && <p>{word(lang, "keepsPlace")}</p>}
        <p className="font-semibold">{word(lang, "notReceipt")}</p>
      </footer>

      {owes && (
        <section className="hidden space-y-2 border-t-2 border-dashed border-stone-500 pt-3 print:block">
          <div className="flex justify-between gap-4">
            <DocumentHeader organizer={organizer} lang={lang} variant="line" />
            <p className="text-sm">{word(lang, "counterPart")}</p>
          </div>
          <p>
            <span className="font-mono font-bold">{invoice.number}</span> · <strong>{name}</strong>
            {village ? ` · ${village}` : ""}
          </p>
          <p className="break-words">
            {invoice.lines
              .filter((l) => l.amount > 0)
              .map((l) => `${inLang(lang, l.module_name, l.module_name_hi)} ${rupees(l.amount)}`)
              .join(", ")}
          </p>
          <p>
            {word(lang, "toPay")}: <strong>{rupees(invoice.balance_due)}</strong>
          </p>
          <p className="flex flex-wrap gap-x-6 gap-y-3 pt-2">
            <span>{word(lang, "amountTaken")}: ₹________</span>
            <span>{word(lang, "receiptNumber")}: __________</span>
            <span>{word(lang, "signature")}: ______________</span>
          </p>
        </section>
      )}
    </article>
  );
}
