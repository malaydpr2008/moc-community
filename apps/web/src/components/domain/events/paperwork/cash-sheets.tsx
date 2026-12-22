/**
 * Spec 034: the cash counter's papers. The cash sheet has a line for everyone with a fee, because the
 * site does not know who has paid; the coordinator writes it here. People who owe no fee are listed
 * with those words, so nobody asks them for money (spec 035). For money staff only.
 */
import type { CashSheet } from "@moc-community/api-client";

import { rupees } from "@/lib/events/invoice-labels";
import { pages } from "@/lib/events/paper-kit";

import { PersonNumber, PaperHeader, PaperPage, Signatures, TD, TH, WriteLine, type PaperCommon } from "./paper-frame";
import { paperworkText, pl, type PaperworkLang } from "./paperwork-types";

const NOTES = [500, 200, 100, 50, 20, 10];

function StaffOnly({ lang }: { lang: PaperworkLang }) {
  return (
    <p className="border-2 border-stone-900 px-2 py-0.5 text-center text-xs font-extrabold">
      {pl(lang, "ONLY FOR THE CASH COUNTER. Do not put this up or hand it out.", "केवल कैश काउंटर के लिए। इसे दीवार पर न लगाएँ और न बाँटें।")}
    </p>
  );
}

export function CashSheets({ sheet, blankCount = 0, ...c }: PaperCommon & { sheet: CashSheet; blankCount?: number }) {
  const { lang } = c;
  const perPage = lang === "both" ? 12 : 16;
  type Line = CashSheet["rows"][number] | null;
  // Some empty lines after the last name, for people who turn up on the day.
  const lines: Line[] = [...sheet.rows, ...Array.from({ length: 4 }, () => null)];
  while (lines.length % perPage !== 0) lines.push(null);
  for (let i = 0; i < blankCount * perPage; i += 1) lines.push(null);
  const all = pages(lines, perPage);
  return (
    <>
      {all.map((rows, page) => (
        <PaperPage lang={lang} key={page}>
          <PaperHeader
            {...c}
            title={pl(lang, "Cash sheet", "कैश शीट")}
            sub={`${pl(lang, "Page", "पेज")} ${page + 1} / ${all.length}`}
          />
          <StaffOnly lang={lang} />
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className={`${TH} w-8`}>#</th>
                <th className={`${TH} w-20`}>{pl(lang, "Invoice", "बिल")}</th>
                <th className={TH}>{pl(lang, "Name, village", "नाम, गाँव")}</th>
                <th className={`${TH} w-1/4`}>{pl(lang, "For", "किसके लिए")}</th>
                <th className={`${TH} w-14`}>{pl(lang, "To pay", "देना है")}</th>
                <th className={`${TH} w-14`}>{pl(lang, "Receipt shown", "रसीद दिखाई")}</th>
                <th className={`${TH} w-16`}>{pl(lang, "Taken", "लिया")}</th>
                <th className={`${TH} w-16`}>{pl(lang, "Receipt no.", "रसीद नं.")}</th>
                <th className={`${TH} w-20`}>{pl(lang, "Signature", "हस्ताक्षर")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className="break-inside-avoid">
                  <td className={`${TD} h-10`}>{r ? page * perPage + i + 1 : ""}</td>
                  <td className={`${TD} font-mono text-[10px]`}>{r?.number ?? ""}</td>
                  <td className={TD}>
                    {r && (
                      <>
                        <span className="font-bold">{paperworkText(lang, r.name, r.name_hi)}</span>
                        <PersonNumber of={r} />
                        <span className="block text-[10px]">
                          {[paperworkText(lang, r.village_unit, r.village_unit_hi), r.team_name !== r.name ? r.team_name : ""].filter(Boolean).join(" · ")}
                        </span>
                      </>
                    )}
                  </td>
                  <td className={`${TD} text-[10px]`}>{r?.games.map((g) => paperworkText(lang, g.name, g.name_hi)).join(", ") ?? ""}</td>
                  <td className={`${TD} font-bold tabular-nums`}>{r ? (r.waived ? "₹ ____" : rupees(r.amount)) : ""}</td>
                  <td className={TD} />
                  <td className={TD} />
                  <td className={TD} />
                  <td className={TD} />
                </tr>
              ))}
              <tr className="break-inside-avoid font-bold">
                <td className={`${TD} h-10 text-right`} colSpan={4}>
                  {pl(lang, "Total of this page", "इस पेज का कुल")}
                </td>
                <td className={`${TD} tabular-nums`}>{rupees(rows.reduce((sum, r) => sum + (r?.amount ?? 0), 0))}</td>
                <td className={TD} />
                <td className={TD} />
                <td className={TD} colSpan={2} />
              </tr>
            </tbody>
          </table>
          {page === all.length - 1 && (
            <p className="text-sm font-bold">
              {pl(lang, "To pay on all pages", "सभी पेजों पर देना है")}: {rupees(sheet.total)}
            </p>
          )}
          <Signatures lang={lang} who={[["Money taken by", "पैसे किसने लिए"], ["Date", "तारीख"], ["Checked by", "जाँच किसने की"]]} />
        </PaperPage>
      ))}
    </>
  );
}

export function DayTotalSheet(c: PaperCommon) {
  const { lang } = c;
  return (
    <PaperPage lang={lang}>
      <PaperHeader {...c} title={pl(lang, "Day total sheet", "दिन का कुल हिसाब")} />
      <StaffOnly lang={lang} />
      <div className="grid grid-cols-2 gap-x-6">
        <WriteLine label={pl(lang, "Date", "तारीख")} />
        <WriteLine label={pl(lang, "Counter", "काउंटर")} />
      </div>
      <div className="grid grid-cols-2 items-start gap-4">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={TH}>{pl(lang, "Cash sheet page", "कैश शीट का पेज")}</th>
              <th className={TH}>{pl(lang, "Taken by", "किसने लिया")}</th>
              <th className={`${TH} w-24`}>{pl(lang, "Amount", "राशि")}</th>
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: 16 }, (_, i) => (
              <tr key={i}>
                <td className={`${TD} h-8`} />
                <td className={TD} />
                <td className={TD} />
              </tr>
            ))}
            <tr className="font-bold">
              <td className={`${TD} h-10`} colSpan={2}>
                {pl(lang, "Total of the pages (A)", "सभी पेजों का कुल (A)")}
              </td>
              <td className={TD} />
            </tr>
          </tbody>
        </table>
        <div className="space-y-3">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className={TH}>{pl(lang, "Notes", "नोट")}</th>
                <th className={TH}>{pl(lang, "How many", "कितने")}</th>
                <th className={`${TH} w-24`}>{pl(lang, "Amount", "राशि")}</th>
              </tr>
            </thead>
            <tbody>
              {NOTES.map((n) => (
                <tr key={n}>
                  <td className={`${TD} h-8 font-bold`}>{rupees(n)} ×</td>
                  <td className={TD} />
                  <td className={TD} />
                </tr>
              ))}
              <tr>
                <td className={`${TD} h-8`} colSpan={2}>
                  {pl(lang, "Coins", "सिक्के")}
                </td>
                <td className={TD} />
              </tr>
              <tr className="font-bold">
                <td className={`${TD} h-10`} colSpan={2}>
                  {pl(lang, "Cash counted (B)", "गिना हुआ कैश (B)")}
                </td>
                <td className={TD} />
              </tr>
            </tbody>
          </table>
          <WriteLine label={pl(lang, "Cash in the box at the start (C)", "शुरू में डिब्बे में कैश (C)")} />
          <WriteLine label={pl(lang, "Difference: B − C − A", "अंतर: B − C − A")} />
          <WriteLine label={pl(lang, "Receipts used, from – to", "रसीद नंबर, से – तक")} />
          <WriteLine label={pl(lang, "Note", "टिप्पणी")} />
        </div>
      </div>
      <Signatures lang={lang} who={[["Handed over by", "किसने सौंपा"], ["Received by", "किसने लिया"], ["Date and time", "तारीख और समय"]]} />
    </PaperPage>
  );
}
