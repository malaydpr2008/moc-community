"use client";

import type { EventCategory } from "@moc-community/api-client";
import { Pencil } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BilingualField } from "@/components/domain/bilingual-field";
import { Do, SOFT } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { updateCategory } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const tidy = (text: string) => text.trim().replace(/\s+/g, " ");
const low = (text: string | undefined) => tidy(text ?? "").toLowerCase();

/** The name of the open group, and the place where it is changed in both languages. Entries stay as they are. */
export function GroupName({ group, others }: { group: EventCategory; others: readonly EventCategory[] }) {
  const t = useTranslations("desk.game.rename");
  const locale = useLocale();
  const replyError = useReplyError();
  const { may, changed } = useEventDesk();
  const [open, setOpen] = React.useState(false);
  const [en, setEn] = React.useState("");
  const [hi, setHi] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);

  const start = () => {
    setEn(group.name ?? "");
    setHi(group.name_hi ?? "");
    setProblem(null);
    setOpen(true);
  };
  // Advice only: two groups with one name are hard to tell apart, also when a list is brought in.
  const taken = others.some((c) => c.id !== group.id && ((low(en) && low(c.name) === low(en)) || (low(hi) && low(c.name_hi) === low(hi))));

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    if (!tidy(en) && !tidy(hi)) return setProblem(t("needed"));
    setBusy(true);
    setProblem(null);
    const res = await orOffline(updateCategory(group.id, { name: tidy(en), name_hi: tidy(hi) }));
    setBusy(false);
    // What was typed stays in the boxes.
    if (!res.ok) return setProblem(replyError(res, t("notSaved")));
    setOpen(false);
    await changed(t("saved"));
  };

  if (!open) {
    return (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <p className="min-w-0 break-words font-semibold">{pickField(locale, group, "name")}</p>
        {may.manage && (
          <Do icon={Pencil} onClick={start}>
            {t("open")}
          </Do>
        )}
      </div>
    );
  }
  return (
    <form onSubmit={(e) => void save(e)} className={cn(SOFT, "space-y-3")}>
      <BilingualField id="group-name" label={t("label")} hint={t("hint")} en={en} hi={hi} onEn={setEn} onHi={setHi} maxLength={120} />
      {taken && <p className="font-semibold">{t("taken")}</p>}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {problem}
        </p>
      )}
      <div className="flex flex-wrap gap-2.5">
        <Do type="submit" look="dark" disabled={busy}>
          {t("save")}
        </Do>
        <Do disabled={busy} onClick={() => setOpen(false)}>
          {t("cancel")}
        </Do>
      </div>
    </form>
  );
}
