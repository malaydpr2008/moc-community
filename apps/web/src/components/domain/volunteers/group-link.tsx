"use client";

import { Check } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { checkLink } from "@/lib/whatsapp";
import { cn } from "@/lib/utils";

const BUTTON =
  "inline-flex min-h-12 items-center justify-center rounded-[10px] px-4 text-base font-bold disabled:opacity-60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const LINE = "border border-border bg-card hover:border-primary";

/** The organizer pastes the link of the volunteers' group once (spec 053, story 3). */
export function GroupLink({
  link,
  isPublic,
  count,
  busy,
  onSave,
}: {
  link: string;
  /** The server has just refused a link, because it is that of the group for everybody. */
  isPublic: boolean;
  /** How many people can see the link now. */
  count: number;
  busy: boolean;
  onSave: (link: string) => Promise<boolean>;
}) {
  const t = useTranslations("volunteers.group");
  const [open, setOpen] = React.useState(false);
  const [raw, setRaw] = React.useState("");
  const [wrong, setProblem] = React.useState<"other" | "wrong" | null>(null);
  const problem = wrong ?? (isPublic ? "public" : null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const found = raw.trim() ? checkLink("group", raw) : ({ link: "", problem: "wrong" } as const);
    setProblem(found.problem);
    if (found.problem || !(await onSave(found.link))) return;
    setOpen(false);
    setRaw("");
  };

  return (
    <section className="space-y-3 rounded-[14px] border border-border bg-card p-3.5">
      <div>
        <h2 className="font-heading text-xl font-bold">{t("title")}</h2>
        <p className="text-muted-foreground">{t("text")}</p>
      </div>
      {link && !open ? (
        <>
          <p role="status" className="flex items-start gap-2 font-bold text-emerald-800 dark:text-emerald-300">
            <Check className="mt-0.5 h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
            {t("seen", { count })}
          </p>
          <div className="flex flex-wrap gap-2">
            <a href={link} target="_blank" rel="noopener noreferrer" className={cn(BUTTON, LINE, "flex-1")}>
              {t("tryIt")}
            </a>
            <button type="button" disabled={busy} onClick={() => setOpen(true)} className={cn(BUTTON, LINE, "flex-1")}>
              {t("change")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (window.confirm(t("confirmRemove"))) void onSave("");
              }}
              className={cn(BUTTON, LINE, "flex-1")}
            >
              {t("remove")}
            </button>
          </div>
        </>
      ) : (
        <form onSubmit={save} className="space-y-2.5">
          <Label htmlFor="group-link">{t("label")}</Label>
          <Input
            id="group-link"
            inputMode="url"
            autoComplete="off"
            maxLength={300}
            placeholder="https://chat.whatsapp.com/…"
            value={raw}
            aria-invalid={problem !== null}
            aria-describedby={problem ? "group-link-problem" : undefined}
            onChange={(e) => {
              setRaw(e.target.value);
              setProblem(null);
            }}
          />
          {problem && (
            <p id="group-link-problem" role="alert" className="font-semibold text-destructive">
              {t(`problem.${problem}`)}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={busy} className={cn(BUTTON, "flex-1 bg-foreground text-background hover:opacity-90")}>
              {t("save")}
            </button>
            {open && (
              <button type="button" onClick={() => setOpen(false)} className={cn(BUTTON, LINE)}>
                {t("cancel")}
              </button>
            )}
          </div>
        </form>
      )}
      <details>
        <summary className="min-h-12 cursor-pointer py-3 font-semibold">{t("tipsTitle")}</summary>
        <ul className="list-disc space-y-1 pl-5">
          <li>{t("tip1")}</li>
          <li>{t("tip2")}</li>
          <li>{t("tip3")}</li>
        </ul>
      </details>
    </section>
  );
}
