/**
 * Spec 032 (FR-030): the blank sign-up form, and the same form for a request after the last date.
 * Always blank here: a filled one holds private details and stays with the organizers.
 */
import type { FestivalDetail } from "@moc-community/api-client";

import { rupees } from "@/lib/events/document-lang";
import { formGames } from "@/lib/events/paper-kit";

import { PaperHeader, PaperPage, Tick, WriteLine, type PaperCommon } from "./paper-frame";
import { paperworkText, pl } from "./paperwork-types";

export function SignupForm({ event, late = false, ...c }: PaperCommon & { event: FestivalDetail; late?: boolean }) {
  const { lang } = c;
  return (
    <PaperPage lang={lang}>
      <PaperHeader {...c} title={late ? pl(lang, "Late request form", "देर से नाम देने का फ़ॉर्म") : pl(lang, "Sign-up form", "नाम लिखाने का फ़ॉर्म")} />
      {late && (
        <p className="border border-stone-700 p-1.5 text-xs font-semibold">
          {pl(
            lang,
            "The last date has passed. This is a request, not an entry, until the organizers accept it. Pay only after that.",
            "आखिरी तारीख निकल चुकी है। आयोजकों की मंज़ूरी तक यह केवल अनुरोध है, प्रविष्टि नहीं। मंज़ूरी के बाद ही भुगतान करें।",
          )}
        </p>
      )}
      <div className="grid grid-cols-2 gap-x-6 gap-y-1">
        <WriteLine label={pl(lang, "Full name", "पूरा नाम")} className="col-span-2" />
        <WriteLine label={pl(lang, "Father's / husband's name", "पिता / पति का नाम")} className="col-span-2" />
        <WriteLine label={pl(lang, "Village", "गाँव")} />
        <WriteLine label={pl(lang, "Phone", "फ़ोन")} />
        <WriteLine label={pl(lang, "Age", "उम्र")} />
        <div className="flex items-end gap-5 text-sm">
          <Tick>{pl(lang, "Male", "पुरुष")}</Tick>
          <Tick>{pl(lang, "Female", "महिला")}</Tick>
        </div>
      </div>
      <p className="text-sm font-bold">{pl(lang, "Tick the games, and the group", "खेल और समूह पर ✓ लगाएँ")}</p>
      <div className="columns-2 gap-3">
        {formGames(event.modules).map(({ game, groups }) => (
          <div key={game.id} className="mb-1 flex break-inside-avoid gap-2 border border-stone-700 p-1 text-xs">
            <span className="h-4 w-4 shrink-0 border-2 border-stone-800" />
            <div className="min-w-0 flex-1">
              <span className="font-bold">{paperworkText(lang, game.name, game.name_hi)}</span>
              {groups.length > 1 && (
                <span className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[10px]">
                  {groups.map((g) => (
                    <span key={g.id} className="inline-flex items-center gap-1">
                      <span className="inline-block h-2.5 w-2.5 shrink-0 border border-stone-800" />
                      {paperworkText(lang, g.name, g.name_hi)}
                    </span>
                  ))}
                </span>
              )}
            </div>
            <span className="shrink-0 tabular-nums">
              {game.entry_fee_amount ? rupees(game.entry_fee_amount) : pl(lang, "Free", "निःशुल्क")}
            </span>
          </div>
        ))}
      </div>
      <WriteLine label={pl(lang, "Doubles partner (game, name)", "जोड़ीदार (खेल, नाम)")} />
      <WriteLine label={pl(lang, "Team (game, team name)", "टीम (खेल, टीम का नाम)")} />
      {late && <WriteLine label={pl(lang, "Why is it late?", "देर का कारण")} />}
      <div className="grid break-inside-avoid grid-cols-2 gap-x-6 pt-2">
        <WriteLine label={pl(lang, "Signature (a parent signs for a child)", "हस्ताक्षर (बच्चे के लिए माता-पिता)")} className="col-span-2" />
      </div>
      <p className="text-[10px] text-stone-600">
        {pl(
          lang,
          "The organizers keep this paper. Only your name, village and games appear on public lists.",
          "यह कागज़ आयोजकों के पास रहेगा। सार्वजनिक सूची में केवल नाम, गाँव और खेल दिखेंगे।",
        )}
      </p>
      <div className="break-inside-avoid space-y-1 border-2 border-stone-900 p-2">
        <p className="text-xs font-bold">{pl(lang, "For the organizers", "आयोजकों के लिए")}</p>
        <div className="grid grid-cols-2 gap-x-6">
          <WriteLine label={pl(lang, "Taken by", "किसने लिया")} />
          <WriteLine label={pl(lang, "Date and time", "तारीख और समय")} />
          <WriteLine label={pl(lang, "Entry number", "प्रविष्टि नंबर")} />
          <div className="flex flex-wrap items-end gap-x-5 gap-y-1 text-sm">
            {late && <Tick>{pl(lang, "Accepted", "मंज़ूर")}</Tick>}
            {late && <Tick>{pl(lang, "Refused", "नामंज़ूर")}</Tick>}
            <Tick>{pl(lang, "Typed into the website", "वेबसाइट पर लिखा")}</Tick>
          </div>
        </div>
      </div>
    </PaperPage>
  );
}
