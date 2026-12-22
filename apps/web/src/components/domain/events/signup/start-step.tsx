"use client";

import * as React from "react";
import { Check } from "lucide-react";
import { useTranslations } from "next-intl";

import { BigChoice, LINE_BUTTON, STEP_TITLE, StepTitle } from "@/components/domain/events/signup/parts";
import { SignInButton } from "@/components/domain/events/sign-in-button";

export function Reasons({ keys }: { keys: readonly string[] }) {
  const t = useTranslations("signup");
  return (
    <ul className="space-y-2.5">
      {keys.map((key) => (
        <li key={key} className="flex gap-2.5">
          <Check className="mt-0.5 h-5.5 w-5.5 shrink-0 text-success dark:text-emerald-400" strokeWidth={2.5} aria-hidden="true" />
          <span>{t(key)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Visitors are asked once to sign up; "no thanks" is as easy to press (FR-022). */
export function StartStep({
  slug,
  onGuest,
  children,
}: {
  slug: string;
  onGuest: () => void;
  children?: React.ReactNode;
}) {
  const t = useTranslations("signup");
  return (
    <div className="max-w-xl space-y-5">
      <div className="space-y-1.5">
        <h1 className={STEP_TITLE}>{t("startTitle")}</h1>
        <p className="text-muted-foreground">{t("purpose")}</p>
      </div>
      <section className="space-y-4 rounded-[14px] bg-accent p-5">
        <h2 className="font-heading text-[21px] font-bold leading-7">{t("signUpFirst")}</h2>
        <Reasons keys={["reason.filled", "reason.place", "reason.approval"]} />
        <SignInButton next={`/events/${slug}/digitize`} wide>
          {t("signUpOrIn")}
        </SignInButton>
      </section>
      <button type="button" onClick={onGuest} className={LINE_BUTTON}>
        {t("asGuest")}
      </button>
      <p className="text-muted-foreground">{t("signUpLater")}</p>
      {children}
    </div>
  );
}

/** The first line for everyone who has signed in, in both languages (FR-023). */
export function WhoQuestion({
  me,
  isSelf,
  isOther,
  onSelf,
  onOther,
}: {
  me: string;
  isSelf: boolean;
  isOther: boolean;
  onSelf: () => void;
  onOther: () => void;
}) {
  const t = useTranslations("signup");
  return (
    <section className="space-y-3.5">
      <div className="space-y-1">
        <StepTitle>{t("who")}</StepTitle>
        <p className="text-[17px] text-muted-foreground">{t("whoOtherLanguage")}</p>
      </div>
      <div role="group" aria-label={t("who")} className="space-y-2.5">
        <BigChoice title={t("myself")} text={me} on={isSelf} onPick={onSelf} />
        <BigChoice title={t("someoneElse")} text={t("someoneElseHint")} on={isOther} onPick={onOther} />
      </div>
    </section>
  );
}
