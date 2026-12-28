"use client";

import { Search, UserPlus, Users } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useSitePeople } from "@/components/domain/events/use-members";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { BUTTON, DARK, INPUT, LINE, PROBLEM } from "@/components/domain/news/bits";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { orOffline } from "@/lib/connection";
import { combineCategoryPair, type PartnerChoice } from "@/lib/events/intake-api";
import { byWords, newPartnerName, partnerFound } from "@/lib/events/partner";
import { cn } from "@/lib/utils";

type Chosen = PartnerChoice & { name: string };

/** One player who looks for a partner gets one: somebody else who looks, a person of the site, or a new name. */
export function PartnerSheet({
  groupId,
  groupName,
  entryId,
  name,
  looking,
  inGroup,
  wish = "",
  suggestionId,
  onClose,
  onSaved,
}: {
  groupId: string;
  groupName: string;
  entryId: string;
  name: string;
  /** The others of this group who look for a partner. */
  looking: readonly { entry: string; person?: string | null; name: string; otherName?: string; village?: string }[];
  /** Everybody who is in the group already, by the id of the person. */
  inGroup: ReadonlySet<string>;
  /** The name that somebody wrote as the partner: the search begins with it. */
  wish?: string;
  /** The request of a visitor that this pair answers. */
  suggestionId?: string;
  onClose: () => void;
  onSaved: (pair: string, data: unknown) => void;
}) {
  const t = useTranslations("partner");
  const replyError = useReplyError();
  const { people, state } = useSitePeople(true);
  const [typed, setTyped] = React.useState(wish);
  const [chosen, setChosen] = React.useState<Chosen | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [overLimit, setOverLimit] = React.useState(false);

  const others = byWords(looking, typed, (l) => [l.name, l.otherName, l.village].filter(Boolean).join(" "));
  const found = partnerFound(people, typed, inGroup);
  const alsoLook = new Set(looking.map((l) => l.person));
  const here = found.here.filter((p) => !alsoLook.has(p.id));
  const fresh = newPartnerName(typed);

  const choose = (next: Chosen | null) => {
    setProblem(null);
    setOverLimit(false);
    setChosen(next);
  };

  const save = async (anyway = false) => {
    if (!chosen || busy) return;
    const { name: partner, ...who } = chosen;
    setBusy(true);
    setProblem(null);
    setOverLimit(false);
    const res = await orOffline(combineCategoryPair(groupId, { registration_a_id: entryId, ...who, ...(suggestionId ? { suggestion_id: suggestionId } : {}), ...(anyway ? { override_cap: true } : {}) }));
    setBusy(false);
    if (res.ok) return onSaved(`${name} & ${partner}`, res.data);
    const code = String(res.errorBody?.code ?? "");
    if (code === "entry_limit_exceeded") setOverLimit(true);
    setProblem(t.has(`problem.${code}`) ? t(`problem.${code}`) : replyError(res, t(res.status === 0 ? "problem.offline" : "problem.other")));
  };

  const row = (key: string, text: string, village: string | null | undefined, who: Chosen, icon?: React.ReactNode) => (
    <li key={key}>
      <button
        type="button"
        disabled={busy}
        onClick={() => choose(who)}
        className="flex min-h-12 w-full items-center gap-3 rounded-lg border border-border bg-background px-3 py-2 text-left text-base hover:border-foreground"
      >
        {icon}
        <span className="min-w-0 break-words">
          <span className="font-semibold">{text}</span>
          {village && <span className="text-muted-foreground"> · {village}</span>}
        </span>
      </button>
    </li>
  );

  return (
    <Sheet open onOpenChange={(open) => !open && !busy && onClose()}>
      <SheetContent className="block overflow-y-auto overscroll-contain p-4 pb-10">
        <SheetHeader className="min-h-12 pr-14">
          <SheetTitle className="break-words font-heading text-xl">{t("title", { name })}</SheetTitle>
          <SheetDescription className="break-words text-base">{groupName}</SheetDescription>
        </SheetHeader>
        {chosen ? (
          <div className="space-y-4 pt-4">
            <p className="break-words rounded-xl bg-secondary p-4 text-lg font-bold">
              {name} & {chosen.name}
            </p>
            {problem && (
              <p role="alert" className={PROBLEM}>
                {problem}
              </p>
            )}
            <button type="button" disabled={busy} onClick={() => void save(overLimit)} className={cn(BUTTON, DARK, "w-full")}>
              <Users className="h-5 w-5" aria-hidden="true" />
              {t(busy ? "saving" : overLimit ? "anyway" : "save")}
            </button>
            <button type="button" disabled={busy} onClick={() => choose(null)} className={cn(BUTTON, LINE, "w-full")}>
              {t("other")}
            </button>
          </div>
        ) : (
          <div className="space-y-5 pt-4">
            <label className="block">
              <span className="block pb-1 text-base font-semibold">{t("search")}</span>
              <span className="relative block">
                <Search className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-muted-foreground" aria-hidden="true" />
                <input
                  value={typed}
                  onChange={(e) => setTyped(e.target.value)}
                  placeholder={t("searchHint")}
                  maxLength={120}
                  autoComplete="off"
                  className={cn(INPUT, "min-h-12 pl-10")}
                />
              </span>
            </label>
            {fresh && state === "loading" && <p className="text-base text-muted-foreground">{t("loading")}</p>}
            {fresh && state === "missing" && (
              <p role="alert" className={PROBLEM}>
                {t("noList")}
              </p>
            )}
            {wish && <p className="break-words text-base text-muted-foreground">{t("wish", { name: wish })}</p>}
            {(others.length > 0 || !fresh) && (
              <section className="space-y-2">
                <h3 className="text-base font-bold">{t("looking", { count: others.length })}</h3>
                {others.length > 0 && (
                  <ul className="space-y-2">{others.map((l) => row(l.entry, l.name, l.village, { registration_b_id: l.entry, name: l.name }))}</ul>
                )}
              </section>
            )}
            {fresh && here.length > 0 && (
              <p className="break-words rounded-lg bg-secondary p-3 text-base">{t("here", { names: here.map((p) => p.full_name).join(", ") })}</p>
            )}
            {fresh && state !== "loading" && (
              <ul className="space-y-2">
                {found.free.map((p) => row(p.id, p.full_name, p.village_unit, { member_b_id: p.id, name: p.full_name }))}
                {row("new", t("fresh", { name: fresh }), null, { guest_b_name: fresh, name: fresh }, <UserPlus className="h-5 w-5 shrink-0" aria-hidden="true" />)}
              </ul>
            )}
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
