/** Spec 032 (FR-030): players, captain and signature for every team game; blank without a team. */
import { teamLines } from "@/lib/events/paper-kit";

import { PersonNumber, PaperHeader, PaperPage, Signatures, TD, TH, WriteLine, type PaperCommon } from "./paper-frame";
import { paperworkText, pl, type PaperworkCategory, type PaperworkModule, type PaperworkParticipant } from "./paperwork-types";

const MATCHES = [1, 2, 3, 4, 5];

export function TeamSheet({
  module,
  category,
  team,
  ...c
}: PaperCommon & { module: PaperworkModule; category?: PaperworkCategory; team?: PaperworkParticipant }) {
  const { lang } = c;
  const players = [...(team?.team_players ?? [])].sort((a, b) => Number(b.is_captain) - Number(a.is_captain));
  const lines = teamLines(players.length, category?.squad_max, category?.playing);
  return (
    <PaperPage lang={lang}>
      <PaperHeader {...c} module={module} category={category} title={pl(lang, "Team sheet", "टीम शीट")} />
      {team ? (
        <p className="text-sm">
          {pl(lang, "Team", "टीम")}: <span className="text-base font-extrabold">{paperworkText(lang, team.display_name, team.display_name_hi)}</span>
        </p>
      ) : (
        <WriteLine label={pl(lang, "Team name", "टीम का नाम")} />
      )}
      <p className="text-xs">
        {team
          ? pl(lang, "Correct the list, then tick who plays in each match.", "सूची ठीक करें, फिर हर मैच में खेलने वालों पर ✓ लगाएँ।")
          : pl(lang, "Write the captain first. Tick who plays in each match.", "पहले कप्तान का नाम लिखें। हर मैच में खेलने वालों पर ✓ लगाएँ।")}
      </p>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className={`${TH} w-8`}>#</th>
            <th className={TH}>{pl(lang, "Player", "खिलाड़ी")}</th>
            <th className={TH}>{pl(lang, "Village", "गाँव")}</th>
            <th className={`${TH} w-14`}>{pl(lang, "Shirt", "जर्सी")}</th>
            <th className={`${TH} w-8`}>C</th>
            {MATCHES.map((n) => (
              <th key={n} className={`${TH} w-8 text-center`}>
                {pl(lang, "M", "मै")}
                {n}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: lines }, (_, i) => {
            const p = players[i];
            return (
              <tr key={i} className="break-inside-avoid">
                <td className={`${TD} h-8`}>{i + 1}</td>
                <td className={TD}>
                  {p ? paperworkText(lang, p.name, p.name_hi) : ""}
                  {p && <PersonNumber of={p} />}
                </td>
                <td className={TD}>{p ? paperworkText(lang, p.village, p.village_hi) : ""}</td>
                <td className={TD} />
                <td className={`${TD} text-center font-bold`}>{p?.is_captain || (!team && i === 0) ? "C" : ""}</td>
                {MATCHES.map((n) => (
                  <td key={n} className={TD} />
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <Signatures lang={lang} who={[["Captain", "कप्तान"], ["Received by", "प्राप्तकर्ता"], ["Date and time", "तारीख और समय"]]} />
    </PaperPage>
  );
}
