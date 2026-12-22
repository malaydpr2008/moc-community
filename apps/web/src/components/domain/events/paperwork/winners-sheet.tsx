/** Spec 032 (FR-030): first, second and third of every group of the chosen games, one after the
 * other to save paper; filled once published. */
import type { PaperworkPackResponse } from "@moc-community/api-client";

import { PaperHeader, PaperPage, Signatures, TD, TH, type PaperCommon } from "./paper-frame";
import { paperworkText, pl, type PaperworkModule } from "./paperwork-types";

type Winner = PaperworkPackResponse["modules"][number]["categories"][number]["winners"][number];

const PLACES: Array<[number, string, string]> = [
  [1, "First", "प्रथम"],
  [2, "Second", "द्वितीय"],
  [3, "Third", "तृतीय"],
];

export function WinnersSheet({
  modules,
  winners,
  ...c
}: PaperCommon & { modules: readonly PaperworkModule[]; winners: ReadonlyMap<string, readonly Winner[]> }) {
  const { lang } = c;
  return (
    <PaperPage lang={lang}>
      <PaperHeader {...c} module={modules.length === 1 ? modules[0] : undefined} title={pl(lang, "Winners sheet", "विजेता सूची")} />
      {modules.flatMap((module) => module.categories.map((cat) => {
        const places = winners.get(cat.id) ?? [];
        return (
          <div key={cat.id} className="break-inside-avoid space-y-1">
            <h2 className="text-sm">
              <span className="font-extrabold">{paperworkText(lang, module.name, module.name_hi)}</span> · {paperworkText(lang, cat.name, cat.name_hi)}
            </h2>
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className={`${TH} w-24`}>{pl(lang, "Place", "स्थान")}</th>
                  <th className={TH}>{pl(lang, "Name / team", "नाम / टीम")}</th>
                  <th className={`${TH} w-1/5`}>{pl(lang, "Village", "गाँव")}</th>
                  <th className={`${TH} w-1/6`}>{pl(lang, "Score / time", "अंक / समय")}</th>
                  <th className={`${TH} w-1/6`}>{pl(lang, "Prize received", "पुरस्कार मिला")}</th>
                </tr>
              </thead>
              <tbody>
                {PLACES.flatMap(([rank, en, hi]) => {
                  const here: Array<Winner | undefined> = places.filter((p) => p.rank === rank);
                  return (here.length > 0 ? here : [undefined]).map((p, i) => (
                    <tr key={`${rank}-${i}`}>
                      <td className={`${TD} h-8 font-bold`}>{pl(lang, en, hi)}</td>
                      <td className={TD}>{p ? paperworkText(lang, p.display_name, p.display_name_hi) : ""}</td>
                      <td className={TD}>{p ? paperworkText(lang, p.village_unit, p.village_unit_hi) : ""}</td>
                      <td className={TD}>{p?.result_note ?? ""}</td>
                      <td className={TD} />
                    </tr>
                  ));
                })}
              </tbody>
            </table>
          </div>
        );
      }))}
      <Signatures lang={lang} who={[["Scorer / judge", "स्कोरर / निर्णायक"], ["Organizer", "आयोजक"], ["Date and time", "तारीख और समय"]]} />
    </PaperPage>
  );
}
