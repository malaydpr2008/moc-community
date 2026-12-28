/**
 * Spec 032 (FR-030): the empty entry form, and the same form for a request after the last date. Always empty here: a
 * filled one holds private details and stays with the organizers.
 */
import type { FestivalDetail } from "@moc-community/api-client";

import { formGames } from "@/lib/events/paper-kit";
import { nameOf, words } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { PaperHead, PaperPage, Tick, WriteLine, type PaperCommon } from "./paper-frame";

export function EntryForm({ games, late = false, ...c }: PaperCommon & { games: FestivalDetail["modules"]; late?: boolean }) {
  const { lang } = c;
  const say = words(lang);
  const rows = formGames(games);
  return (
    <PaperPage lang={lang} className="space-y-2">
      <PaperHead {...c} title={late ? say("Late request", "देर से आया अनुरोध") : say("Entry form", "एंट्री फ़ॉर्म")} />
      {late && (
        <p className="border border-stone-700 p-1.5 text-sm font-semibold">
          {say(
            "The last date is over. This is a request, not an entry, until the organizers accept it.",
            "आखिरी तारीख निकल चुकी है। आयोजकों की मंज़ूरी तक यह केवल अनुरोध है, एंट्री नहीं।",
          )}
        </p>
      )}
      <div className="grid grid-cols-2 gap-x-6 gap-y-1.5">
        <WriteLine label={say("Full name", "पूरा नाम")} className="col-span-2" />
        <WriteLine label={say("Father's or husband's name", "पिता या पति का नाम")} className="col-span-2" />
        <WriteLine label={say("Village", "गाँव")} />
        <WriteLine label={say("Phone", "फ़ोन")} />
        <WriteLine label={say("Age", "उम्र")} />
        <div className="flex items-end gap-5 text-sm">
          <Tick>{say("Male", "पुरुष")}</Tick>
          <Tick>{say("Female", "महिला")}</Tick>
        </div>
      </div>
      <p className="pt-1 text-base font-extrabold">{say("Tick the games, and the group", "खेल और समूह पर ✓ लगाएँ")}</p>
      {/* So many games that two columns would not leave the form on one page. */}
      <div className={cn("gap-2", rows.length > 12 ? "columns-3" : "columns-2")}>
        {rows.map(({ game, groups }) => (
          <div key={game.id} className="mb-1.5 flex break-inside-avoid items-start gap-2 border border-stone-700 px-1.5 py-1 text-sm leading-5">
            <Tick className="mt-0.5" />
            <div className="min-w-0 flex-1">
              <span className="font-bold">{nameOf(lang, game)}</span>
              {groups.length > 1 && (
                <span className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px]">
                  {groups.map((g) => (
                    <span key={g.id} className="inline-flex items-center gap-1">
                      <span className="inline-block h-3 w-3 shrink-0 border border-black" />
                      {nameOf(lang, g)}
                    </span>
                  ))}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
      <WriteLine label={say("Partner (game, name)", "जोड़ीदार (खेल, नाम)")} />
      <WriteLine label={say("Team (game, name of the team)", "टीम (खेल, टीम का नाम)")} />
      {late && <WriteLine label={say("Why it is late", "देर का कारण")} />}
      <WriteLine label={say("Signature (a parent signs for a child)", "हस्ताक्षर (बच्चे के लिए माता-पिता)")} className="pt-2" />
      <p className="text-[11px] text-stone-700">
        {say(
          "The organizers keep this paper. Only the name, the village and the games appear on public lists.",
          "यह कागज़ आयोजकों के पास रहेगा। सार्वजनिक सूची में केवल नाम, गाँव और खेल दिखेंगे।",
        )}
      </p>
      <div className="break-inside-avoid space-y-1 border-2 border-black p-2">
        <p className="text-xs font-bold">{say("For the organizers", "आयोजकों के लिए")}</p>
        <div className="grid grid-cols-2 gap-x-6">
          <WriteLine label={say("Taken by", "किसने लिया")} />
          <WriteLine label={say("Date and time", "तारीख और समय")} />
          <WriteLine label={say("Entry number", "एंट्री नंबर")} />
          <div className="flex flex-wrap items-end gap-x-5 gap-y-1 text-sm">
            {late && <Tick>{say("Accepted", "मंज़ूर")}</Tick>}
            {late && <Tick>{say("Refused", "नामंज़ूर")}</Tick>}
            <Tick>{say("Typed into the site", "साइट पर लिखा")}</Tick>
          </div>
        </div>
      </div>
    </PaperPage>
  );
}
