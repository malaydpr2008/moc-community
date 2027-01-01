"use client";

import { UserPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useSitePeople } from "@/components/domain/events/use-members";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { BUTTON, DARK, INPUT, PROBLEM } from "@/components/domain/news/bits";
import { orOffline } from "@/lib/connection";
import { combineCategoryPair, type PartnerChoice } from "@/lib/events/intake-api";
import { quickPartners, type QuickPartner } from "@/lib/events/partner";
import { cn } from "@/lib/utils";

interface Single {
  entry: string;
  person: string | null;
  name: string;
  village: string;
  /** The partner's name that somebody wrote. */
  wish: string;
}
type Problem = { text: string; anyway?: QuickPartner };

const choiceOf = (o: QuickPartner): PartnerChoice =>
  o.kind === "looking" ? { registration_b_id: o.id } : o.kind === "person" ? { member_b_id: o.id } : { guest_b_name: o.name };

/** Everybody of a group who looks for a partner, with a field beside each name: type, Enter, next. */
export function PairTyping({
  groupId,
  singles,
  inGroup,
  onSaved,
  onSettled,
}: {
  groupId: string;
  singles: readonly Single[];
  inGroup: ReadonlySet<string>;
  onSaved: (pair: string, data: unknown) => void;
  /** Nothing is on its way any more: the list can be asked for again. */
  onSettled: () => void;
}) {
  const t = useTranslations("pairTyping");
  const tPartner = useTranslations("partner");
  const replyError = useReplyError();
  const [active, setActive] = React.useState<string | null>(null);
  const [typed, setTyped] = React.useState<Record<string, string>>({});
  /** By the entry: the pair that is being saved. Its partner is not offered to others meanwhile. */
  const [saving, setSaving] = React.useState<Record<string, { pair: string; partner: string }>>({});
  const [done, setDone] = React.useState<ReadonlySet<string>>(new Set());
  const [problems, setProblems] = React.useState<Record<string, Problem | undefined>>({});
  const { people, state } = useSitePeople(active !== null);
  const fields = React.useRef(new Map<string, HTMLInputElement>());
  const onTheWay = React.useRef(0);

  const taken = new Set(Object.values(saving).map((s) => s.partner));
  const shown = singles.filter((s) => !done.has(s.entry) && !taken.has(s.entry));
  const free = shown.filter((s) => !saving[s.entry]);
  if (shown.length === 0) return null;

  const save = async (one: Single, partner: QuickPartner, anyway = false) => {
    if (saving[one.entry]) return;
    const pair = `${one.name} & ${partner.name}`;
    const at = free.findIndex((s) => s.entry === one.entry);
    const next = [...free.slice(at + 1), ...free.slice(0, at)].find((s) => s.entry !== partner.id);
    setProblems((p) => ({ ...p, [one.entry]: undefined }));
    setSaving((s) => ({ ...s, [one.entry]: { pair, partner: partner.id } }));
    if (next) fields.current.get(next.entry)?.focus();
    onTheWay.current += 1;
    const res = await orOffline(combineCategoryPair(groupId, { registration_a_id: one.entry, ...choiceOf(partner), ...(anyway ? { override_cap: true } : {}) }));
    onTheWay.current -= 1;
    setSaving((s) => Object.fromEntries(Object.entries(s).filter(([entry]) => entry !== one.entry)));
    if (res.ok) {
      setDone((d) => new Set([...d, one.entry, partner.id]));
      onSaved(pair, res.data);
    } else {
      const code = String(res.errorBody?.code ?? "");
      const text = tPartner.has(`problem.${code}`) ? tPartner(`problem.${code}`) : replyError(res, tPartner(res.status === 0 ? "problem.offline" : "problem.other"));
      setProblems((p) => ({ ...p, [one.entry]: { text: `${pair}: ${text}`, ...(code === "entry_limit_exceeded" ? { anyway: partner } : {}) } }));
    }
    if (onTheWay.current === 0) onSettled();
  };

  return (
    <section className="space-y-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 dark:bg-amber-950/30">
      <div>
        <h3 className="text-lg font-bold">{t("title", { count: free.length })}</h3>
        <p className="text-base">{t("hint")}</p>
      </div>
      <ul className="divide-y divide-amber-300/60">
        {shown.map((one) => {
          const text = typed[one.entry] ?? one.wish;
          const problem = problems[one.entry];
          const busy = saving[one.entry];
          const open = active === one.entry && !busy;
          const { options, here, sure } = open
            ? quickPartners(free.filter((s) => s.entry !== one.entry), people, text, inGroup, state === "ready", one.person)
            : { options: [], here: [], sure: -1 };
          const waits = state === "loading" && text.trim() !== "";
          return (
            <li key={one.entry} className="space-y-2 py-2.5">
              <div className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-2">
                <p className="min-w-0 break-words text-base">
                  <span className="font-semibold">{one.name}</span>
                  {one.village && <span className="text-muted-foreground"> · {one.village}</span>}
                </p>
                {busy ? (
                  <p role="status" className="flex min-h-12 items-center break-words text-base">
                    {t("saving", { pair: busy.pair })}
                  </p>
                ) : (
                  <input
                    ref={(el) => {
                      if (el) fields.current.set(one.entry, el);
                      else fields.current.delete(one.entry);
                    }}
                    value={text}
                    onFocus={() => setActive(one.entry)}
                    onChange={(e) => setTyped((all) => ({ ...all, [one.entry]: e.target.value }))}
                    onKeyDown={(e) => {
                      // Enter also ends a word on a Hindi keyboard.
                      if (e.key !== "Enter" || e.nativeEvent.isComposing) return;
                      e.preventDefault();
                      if (sure >= 0) void save(one, options[sure]);
                    }}
                    aria-label={t("label", { name: one.name })}
                    placeholder={t("placeholder")}
                    maxLength={120}
                    autoComplete="off"
                    enterKeyHint="next"
                    className={cn(INPUT, "min-h-12")}
                  />
                )}
              </div>
              {problem && !busy && (
                <div role="alert" className={cn(PROBLEM, "space-y-2")}>
                  <p className="break-words">{problem.text}</p>
                  {problem.anyway && (
                    <button type="button" onClick={() => void save(one, problem.anyway!, true)} className={cn(BUTTON, DARK)}>
                      {tPartner("anyway")}
                    </button>
                  )}
                </div>
              )}
              {open && waits && <p className="text-base text-muted-foreground">{tPartner("loading")}</p>}
              {open && state === "missing" && text.trim() !== "" && <p className={PROBLEM}>{tPartner("noList")}</p>}
              {open && here.length > 0 && <p className="break-words text-base">{tPartner("here", { names: here.join(", ") })}</p>}
              {open && options.length > 0 && (
                <ul className="flex flex-wrap gap-2">
                  {options.map((o, i) =>
                    o.kind === "new" && waits ? null : (
                      <li key={`${o.kind}-${o.id}`} className="max-w-full">
                        <button
                          type="button"
                          onClick={() => void save(one, o)}
                          className={cn(
                            "flex min-h-12 max-w-full items-center gap-2 rounded-lg border px-3 py-2 text-left text-base",
                            i === sure ? "border-foreground bg-foreground text-background" : "border-border bg-card hover:border-foreground",
                          )}
                        >
                          {o.kind === "new" && <UserPlus className="h-5 w-5 shrink-0" aria-hidden="true" />}
                          <span className="min-w-0 break-words">
                            <span className="font-semibold">{o.kind === "new" ? tPartner("fresh", { name: o.name }) : o.name}</span>
                            {o.village && ` · ${o.village}`}
                            {o.kind === "looking" && text.trim() !== "" && ` · ${t("isLooking")}`}
                          </span>
                        </button>
                      </li>
                    ),
                  )}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
