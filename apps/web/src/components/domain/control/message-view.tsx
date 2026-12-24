"use client";

import { Megaphone } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { Choice, H2, Head, MAIN, Said, SOFT, useNames } from "@/components/domain/control/bits";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { createNotice, fetchNotices, removeNotice } from "@/lib/events/api";
import { generateUuidV4 } from "@/lib/offline/sync-client";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";
import type { EventNotice } from "@moc-community/api-client";

const READY = ["dinner", "rain", "goOn"] as const;
type Ready = (typeof READY)[number] | "own";

/** A message to everybody: dinner, rain, or own words. It changes no time and stops no match (spec 060). */
export function MessageView({ slug, onBack }: { slug: string; onBack: () => void }) {
  const t = useTranslations("control.message");
  const locale = useLocale();
  const names = useNames();
  const [chosen, setChosen] = React.useState<Ready | null>(null);
  const [en, setEn] = React.useState("");
  const [hi, setHi] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [sent, setSent] = React.useState<EventNotice | null>(null);
  const [last, setLast] = React.useState<EventNotice[]>([]);
  // The same message sent again after a lost answer is posted once.
  const id = React.useRef("");

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchNotices(slug));
    if (res.ok && res.data) setLast(res.data.notices.filter((n) => n.important).slice(0, 5));
  }, [slug]);
  React.useEffect(() => void load(), [load]);

  const choose = (what: Ready) => {
    setChosen(what);
    setSent(null);
    setProblem(null);
    id.current = generateUuidV4();
    setEn(what === "own" ? "" : t(`text.${what}.en`));
    setHi(what === "own" ? "" : t(`text.${what}.hi`));
  };
  const write = (set: (value: string) => void) => (value: string) => {
    // Other words are another message.
    id.current = generateUuidV4();
    set(value);
  };

  const failed = (status: number) => setProblem(status === 0 ? "offline" : "failed");

  const send = async () => {
    if (!hasOneOfTwo(en, hi)) return setProblem("empty");
    setBusy(true);
    const res = await orOffline(createNotice(slug, { id: id.current, text: en.trim(), text_hi: hi.trim(), important: true, module_id: null }));
    setBusy(false);
    if (!res.ok || !res.data) return failed(res.status);
    setSent(res.data);
    setChosen(null);
    setProblem(null);
    void load();
  };

  const takeBack = async (notice: EventNotice) => {
    setBusy(true);
    const res = await orOffline(removeNotice(notice.id));
    setBusy(false);
    if (!res.ok) return failed(res.status);
    setSent(null);
    setProblem(null);
    void load();
  };

  return (
    <div className="space-y-5">
      <Head title={t("title")} onBack={onBack} />
      {sent && (
        <Said text={t("sent")} onUndo={() => void takeBack(sent)}>
          <p className="break-words font-normal">{pick(locale, sent.text, sent.text_hi)}</p>
        </Said>
      )}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`problem.${problem}`)}
        </p>
      )}
      <section className="space-y-2">
        <h2 className={H2}>{t("what")}</h2>
        <Choice label={t("what")} columns={2} value={chosen} onPick={choose} options={[...READY, "own" as const].map((k) => ({ value: k, text: t(`kind.${k}`) }))} />
      </section>
      {chosen && (
        <section className="space-y-3">
          <BilingualField id="message" label={t("words")} multiline maxLength={300} en={en} hi={hi} onEn={write(setEn)} onHi={write(setHi)} />
          <p className={SOFT}>{t("who")}</p>
          <button type="button" disabled={busy} onClick={() => void send()} className={cn(BUTTON, MAIN, "min-h-15 w-full")}>
            <Megaphone className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("send")}
          </button>
        </section>
      )}
      {last.length > 0 && (
        <section className="space-y-2">
          <h2 className={H2}>{t("last")}</h2>
          <ul className="divide-y divide-border">
            {last.map((n) => (
              <li key={n.id} className="flex items-center gap-3 py-2.5">
                <span className="min-w-0 flex-1 break-words">
                  {pick(locale, n.text, n.text_hi)}
                  <span className="block text-muted-foreground">{names.time(n.created_at)}</span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm(t("sureTake"))) void takeBack(n);
                  }}
                  className={cn(BUTTON, LINE, "min-h-12 shrink-0")}
                >
                  {t("take")}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
