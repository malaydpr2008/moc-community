/**
 * Spec 032: the words on a printed invoice. Like the other paper sheets, they are here and not in
 * the message files, because one sheet can carry Hindi, English or both, whatever the screen shows.
 */

export type DocumentLang = "en" | "hi" | "both";

export const INVOICE_WORDS = {
  invoice: ["Invoice", "बिल"],
  entrySlip: ["Entry slip", "प्रवेश पर्ची"],
  teamInvoice: ["Team invoice", "टीम का बिल"],
  number: ["Number", "नंबर"],
  date: ["Date", "तारीख"],
  name: ["Name", "नाम"],
  village: ["Village", "गाँव"],
  captain: ["Captain", "कप्तान"],
  game: ["Game", "खेल"],
  group: ["Group", "समूह"],
  fee: ["Fee", "शुल्क"],
  free: ["Free", "निःशुल्क"],
  status: ["Status", "स्थिति"],
  total: ["Total", "कुल"],
  paidSoFar: ["Paid so far", "अब तक भुगतान"],
  toPay: ["To pay", "देना बाकी"],
  player: ["Player", "खिलाड़ी"],
  players: ["Players", "खिलाड़ी"],
  team: ["Team", "टीम"],
  feeChanged: ["The fee changed", "शुल्क बदला है"],
  lookingPartner: ["Looking for a partner", "जोड़ीदार की तलाश"],
  lookingTeam: ["Looking for a team", "टीम की तलाश"],
  stateWAITING: ["Waiting for approval", "मंज़ूरी बाकी"],
  stateNOT_PAID: ["Not paid", "भुगतान बाकी"],
  statePAID: ["Paid", "भुगतान हो गया"],
  stateFREE: ["Free", "निःशुल्क"],
  stateCANCELLED: ["Cancelled", "रद्द"],
  notReceipt: ["This is not a receipt.", "यह रसीद नहीं है।"],
  keepsPlace: [
    "Your entry is safe even before you pay.",
    "भुगतान से पहले भी आपका नाम सूची में सुरक्षित है।",
  ],
  waitingNote: [
    "The organizers will check this entry. Pay only after it is approved.",
    "आयोजक इस प्रविष्टि की जाँच करेंगे। मंज़ूरी के बाद ही भुगतान करें।",
  ],
  teamNote: [
    "The captain can pay for everyone with the team invoice. Each player pays only once.",
    "कप्तान टीम के बिल से सबका भुगतान कर सकता है। हर खिलाड़ी को एक ही बार भुगतान करना है।",
  ],
  counterPart: ["For the cash counter", "कैश काउंटर के लिए"],
  receiptNumber: ["Paper receipt number", "कागज़ी रसीद नंबर"],
  amountTaken: ["Amount taken", "ली गई राशि"],
  signature: ["Signature", "हस्ताक्षर"],
} as const satisfies Record<string, readonly [string, string]>;

export type InvoiceWord = keyof typeof INVOICE_WORDS;

export function inLang(
  lang: DocumentLang,
  en: string | null | undefined,
  hi: string | null | undefined,
): string {
  const english = (en ?? "").trim();
  const hindi = (hi ?? "").trim();
  if (lang === "hi") return hindi || english;
  if (lang === "en") return english || hindi;
  return english && hindi && english !== hindi ? `${hindi} / ${english}` : hindi || english;
}

export function word(lang: DocumentLang, key: InvoiceWord): string {
  const [en, hi] = INVOICE_WORDS[key];
  return inLang(lang, en, hi);
}

/** FR-003: who takes the cash and where, with the organizer's own name from the event. */
export function cashNote(
  lang: DocumentLang,
  organizer: { en: string; hi: string },
): string {
  const en = organizer.en.trim() || organizer.hi.trim();
  const hi = organizer.hi.trim() || organizer.en.trim();
  return inLang(
    lang,
    en
      ? `Pay in cash at the venue. ${en} takes the money and gives you a paper receipt.`
      : "Pay in cash at the venue and take a paper receipt.",
    hi
      ? `कार्यक्रम स्थल पर नकद भुगतान करें। ${hi} पैसे लेकर आपको कागज़ी रसीद देगा।`
      : "कार्यक्रम स्थल पर नकद भुगतान करें और कागज़ी रसीद लें।",
  );
}

export function rupees(amount: number): string {
  return `₹${Math.max(0, Math.round(amount || 0)).toLocaleString("en-IN")}`;
}
