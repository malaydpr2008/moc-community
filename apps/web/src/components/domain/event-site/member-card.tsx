"use client";

import { Check, Phone } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { GoogleMark } from "@/components/domain/google-mark";
import { CARD_TITLE } from "@/components/domain/site/plain-list";
import { Link, usePathname } from "@/i18n/routing";
import { missingFields, signInHref, welcomePath } from "@/lib/join";
import { cn } from "@/lib/utils";

const CARD = "rounded-2xl bg-white p-4.5 text-stone-900 shadow-[0_18px_40px_-12px_rgb(60_15_0/0.55)] lg:p-7";
const BUTTON =
  "inline-flex min-h-13 w-full items-center justify-center gap-3 rounded-[10px] px-4 text-center text-[17px] font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b93a0b] focus-visible:ring-offset-2";
const DARK = "bg-stone-900 text-white hover:bg-stone-700 dark:bg-stone-700";
const LINE = "border border-stone-400 hover:border-primary";

/** The white card of the first block: a visitor becomes a member, a member reaches their own things. */
export function MemberCard({ flat = false, className }: { /** A card between others, not on the orange block. */ flat?: boolean; className?: string }) {
  const t = useTranslations("join");
  const locale = useLocale();
  const pathname = usePathname();
  const { session } = useAuth();
  const here = `${locale === "hi" ? "/hi" : ""}${pathname === "/" && locale === "hi" ? "" : pathname}`;
  const profile = session.authenticated ? session.profile : null;
  const card = flat ? "p-4" : CARD;
  const title = flat ? CARD_TITLE : "break-words font-heading text-[22px] font-extrabold leading-tight tracking-tight lg:text-[28px]";

  if (profile) {
    const missing = missingFields(profile);
    const name = missing.includes("name") ? "" : (profile.full_name ?? "").trim().split(/\s+/)[0];
    return (
      <section aria-label={t("yours")} className={cn(card, "space-y-4", className)}>
        <div>
          <h2 className={title}>
            {name ? t("hello", { name }) : t("helloNoName")}
          </h2>
          <p className="mt-1 flex items-center gap-2">
            {missing.length === 0 && <Check className="h-5 w-5 shrink-0 text-[#0b6b4b]" strokeWidth={3} aria-hidden="true" />}
            {t(missing.length ? "almost" : "isMember")}
          </p>
        </div>
        <div className="grid gap-2.5">
          {missing.length > 0 && (
            <Link href={`/welcome?next=${encodeURIComponent(here)}`} className={cn(BUTTON, DARK)}>
              <Phone className="h-5 w-5" aria-hidden="true" />
              {t("finish")}
            </Link>
          )}
          <Link href="/me" className={cn(BUTTON, missing.length ? LINE : DARK)}>
            {t("myThings")}
          </Link>
        </div>
      </section>
    );
  }

  const next = welcomePath(here, locale);
  return (
    <section aria-labelledby="become-member" className={cn(card, className)}>
      <h2 id="become-member" className={cn(title, !flat && "text-[24px] lg:text-[32px]")}>
        {t("title")}
      </h2>
      <p className={cn("mt-1 leading-6", !flat && "lg:text-lg")}>{t("lead")}</p>
      <ul className={cn("mt-4 hidden space-y-2", !flat && "lg:block")}>
        {(["see", "nothing"] as const).map((key) => (
          <li key={key} className="flex gap-2.5">
            <Check className="mt-0.5 h-5 w-5 shrink-0 text-[#0b6b4b]" strokeWidth={3} aria-hidden="true" />
            {t(key)}
          </li>
        ))}
      </ul>
      <a href={signInHref("google", next, locale)} className={cn(BUTTON, DARK, "mt-3.5 lg:mt-5")}>
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white">
          <GoogleMark className="h-5 w-5" />
        </span>
        {t("google")}
      </a>
      <a
        href={signInHref("email", next, locale)}
        className="-mb-2 flex min-h-12 items-center justify-center rounded-lg font-semibold underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b93a0b]"
      >
        {t("email")}
      </a>
    </section>
  );
}
