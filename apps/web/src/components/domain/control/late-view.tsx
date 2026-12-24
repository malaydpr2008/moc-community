"use client";

import type { FoundPerson, LateGroup } from "@moc-community/api-client";
import { Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Choice, H2, Head, MAIN, SOFT } from "@/components/domain/control/bits";
import { SearchBox } from "@/components/domain/search-box";
import { usePeople } from "@/components/domain/control/use-people";
import { BUTTON, DONE, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { addLatePlayer, fetchLateGroups } from "@/lib/events/control-api";
import { normalizePhone } from "@/lib/members";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** Somebody came late and wants to play: possible while a place in the group is free (ADR 0016). */
export function LateView({ slug, onBack }: { slug: string; onBack: () => void }) {
  const t = useTranslations("control");
  const locale = useLocale();
  const [groups, setGroups] = React.useState<LateGroup[] | null>(null);
  const [group, setGroup] = React.useState<string | null>(null);
  const [text, setText] = React.useState("");
  const [person, setPerson] = React.useState<FoundPerson | null>(null);
  const [isNew, setIsNew] = React.useState(false);
  const [village, setVillage] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [problem, setProblem] = React.useState<string | null>(null);
  const [done, setDone] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const { people, searching } = usePeople(slug, "control", person || isNew ? "" : text);

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchLateGroups(slug));
    if (res.ok && res.data) setGroups(res.data);
    else setProblem(res.status === 0 ? "offline" : "failed");
  }, [slug]);
  React.useEffect(() => void load(), [load]);

  const chosen = groups?.find((g) => g.id === group) ?? null;
  const name = person ? pickField(locale, person, "name") : text.trim();
  const groupName = (g: LateGroup) =>
    [pickField(locale, g, "module_name"), pickField(locale, g, "name")].filter(Boolean).join(" · ");

  const add = async () => {
    if (!chosen) return;
    const number = normalizePhone(phone);
    if (!person && (!name || !village.trim() || !number)) {
      setProblem(number === null ? "phone" : "details_missing");
      return;
    }
    setBusy(true);
    setProblem(null);
    const res = await orOffline(
      addLatePlayer(slug, {
        category_id: chosen.id,
        member_id: person?.id ?? null,
        name: person ? "" : name,
        village_unit: person ? "" : village.trim(),
        phone: person ? "" : (number ?? ""),
      }),
    );
    setBusy(false);
    if (!res.ok || !res.data) {
      const code = String(res.errorBody?.code ?? "");
      setProblem(res.status === 0 ? "offline" : t.has(`lateProblem.${code}`) ? code : "failed");
      return;
    }
    setDone(t("lateDone", { name, group: groupName(chosen) }));
    setPerson(null);
    setIsNew(false);
    setText("");
    setVillage("");
    setPhone("");
    void load();
  };

  return (
    <div className="space-y-5">
      <Head title={t("lateAdd")} onBack={onBack} />
      {done && (
        <p role="status" className={DONE}>
          {done}
        </p>
      )}
      <section className="space-y-2">
        <h2 className={H2}>{t("lateName")}</h2>
        {person ? (
          <div className="flex items-center gap-2 rounded-xl border border-foreground p-3">
            <span className="min-w-0 flex-1 break-words">
              <strong className="block text-[17px]">{pickField(locale, person, "name")}</strong>
              <span className="text-muted-foreground">{pickField(locale, person, "village_unit")}</span>
            </span>
            <button type="button" onClick={() => setPerson(null)} className={cn(BUTTON, LINE, "min-h-12")}>
              {t("change")}
            </button>
          </div>
        ) : (
          <>
            <SearchBox label={t("findName")} value={text} onChange={setText} />
            {!isNew && people.length > 0 && (
              <ul className="grid gap-2">
                {people.map((p) => (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setPerson(p);
                        setDone(null);
                      }}
                      className={cn(BUTTON, LINE, "w-full flex-col items-start gap-0 py-2 text-left")}
                    >
                      {pickField(locale, p, "name")}
                      <span className="text-base font-normal text-muted-foreground">{pickField(locale, p, "village_unit")}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {!isNew && text.trim().length > 1 && !searching && (
              <button type="button" onClick={() => setIsNew(true)} className={cn(BUTTON, LINE, "w-full")}>
                <Plus className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t("newPerson", { name: text.trim() })}
              </button>
            )}
            {isNew && (
              <div className="space-y-3">
                <label className="block space-y-1.5">
                  <span className="font-semibold">{t("village")}</span>
                  <input value={village} maxLength={120} onChange={(e) => setVillage(e.target.value)} className={cn(INPUT, "min-h-13")} />
                </label>
                <label className="block space-y-1.5">
                  <span className="font-semibold">{t("phone")}</span>
                  <input
                    type="tel"
                    inputMode="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className={cn(INPUT, "min-h-13")}
                  />
                </label>
                <p className="text-muted-foreground">{t("newNeeds")}</p>
              </div>
            )}
          </>
        )}
      </section>
      <section className="space-y-2">
        <h2 className={H2}>{t("lateGroup")}</h2>
        {!groups && !problem && <LoadingBox className="h-24 rounded-xl bg-secondary" />}
        {groups?.length === 0 && <p className={SOFT}>{t("noLateGroup")}</p>}
        <Choice
          label={t("lateGroup")}
          value={group}
          onPick={(id) => {
            setGroup(id);
            setProblem(null);
          }}
          options={(groups ?? []).map((g) => ({ value: g.id, text: groupName(g) }))}
        />
      </section>
      {chosen &&
        (chosen.problem ? (
          <p className={PROBLEM}>{t(`lateProblem.${chosen.problem}`)}</p>
        ) : (
          <p className={DONE}>{chosen.free === null ? t("freeNoLimit") : t("freePlaces", { count: chosen.free })}</p>
        ))}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`lateProblem.${problem}`)}
        </p>
      )}
      {chosen && !chosen.problem && name && (person || isNew) && (
        <button type="button" disabled={busy} onClick={() => void add()} className={cn(BUTTON, MAIN, "min-h-15 w-full")}>
          <Plus className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("addName", { name })}
        </button>
      )}
    </div>
  );
}
