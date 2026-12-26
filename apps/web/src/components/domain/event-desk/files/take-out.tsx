"use client";

import { Download } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Pick } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { getEntriesFile, getGamesFile, type FileKind } from "@/lib/events/files-api";
import { downloadBracketsExcel, downloadPeopleList } from "@/lib/events/ops-api";
import { pickField } from "@/lib/pick";

const KINDS: readonly FileKind[] = ["xlsx", "csv", "md"];
const ONLY_EXCEL: readonly FileKind[] = ["xlsx"];

/** Spec 076: the lists of the event as files. Each one of the first three can be brought in again. */
export function TakeOut({ game }: { game: string }) {
  const t = useTranslations("desk.files.out");
  const locale = useLocale();
  const { slug, festival, say } = useEventDesk();
  const [one, setOne] = React.useState(game);
  const [hindi, setHindi] = React.useState(false);
  const [busy, setBusy] = React.useState("");
  if (!festival) return null;

  const more = { hindi, game: one, lang: locale };
  type Get = (kind: FileKind) => ReturnType<typeof getGamesFile>;
  const lists: { key: string; kinds: readonly FileKind[]; get: Get }[] = [
    { key: "entries", kinds: KINDS, get: (kind) => getEntriesFile(slug, kind, { ...more, staff: false }) },
    { key: "staff", kinds: KINDS, get: (kind) => getEntriesFile(slug, kind, { ...more, staff: true }) },
    { key: "games", kinds: KINDS, get: (kind) => getGamesFile(slug, kind, one, locale) },
  ];
  const whole: typeof lists = [
    { key: "people", kinds: ONLY_EXCEL, get: () => downloadPeopleList(slug) },
    { key: "draws", kinds: ONLY_EXCEL, get: () => downloadBracketsExcel(slug) },
  ];
  const take = async (name: string, request: ReturnType<Get>) => {
    setBusy(name);
    const res = await request;
    setBusy("");
    if (res.ok) say(t("got", { name: res.filename ?? "" }));
    else say(null, t(res.status === 401 || res.status === 403 ? "forbidden" : res.status === 0 ? "offline" : "failed"));
  };
  const rows = (some: typeof lists) => (
    <ul className="divide-y divide-border border-y border-border">
      {some.map(({ key, kinds, get }) => (
        <li key={key} className="flex flex-wrap items-center gap-x-6 gap-y-2.5 py-3.5">
          <div className="min-w-0 flex-[1_1_18rem]">
            <h3 className="text-[17px] font-bold leading-6">{t(key)}</h3>
            <p className="text-muted-foreground">{t(`${key}Sub`)}</p>
          </div>
          <div className="flex w-full flex-wrap gap-2 sm:w-auto">
            {kinds.map((kind) => {
              const name = `${key}.${kind}`;
              return (
                <Do
                  key={kind}
                  icon={Download}
                  disabled={busy !== ""}
                  aria-label={`${t(key)}: ${t(`kind.${kind}`)}`}
                  onClick={() => void take(name, get(kind))}
                  className="flex-1 sm:flex-none"
                >
                  {t(busy === name ? "getting" : `kind.${kind}`)}
                </Do>
              );
            })}
          </div>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="space-y-6">
      <section className="space-y-3">
        <p>{t("lead")}</p>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <Pick
            label={t("which")}
            value={one}
            onChange={setOne}
            options={[{ value: "", text: t("allGames") }, ...festival.modules.map((m) => ({ value: m.id, text: pickField(locale, m, "name") }))]}
            className="sm:max-w-sm"
          />
          <label className="flex min-h-12 cursor-pointer items-center gap-3">
            <input type="checkbox" checked={hindi} onChange={(e) => setHindi(e.target.checked)} className="h-6 w-6 accent-foreground" />
            <span>{t("hindi")}</span>
          </label>
        </div>
        {rows(lists)}
      </section>
      <section className="space-y-3">
        <h2 className="font-heading text-xl font-bold leading-7">{t("whole")}</h2>
        {rows(whole)}
      </section>
    </div>
  );
}
