"use client";

import { Check, MessageCircle } from "lucide-react";
import { useTranslations } from "next-intl";

import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { useSite } from "@/components/domain/site-provider";
import { useOpened } from "@/components/domain/use-opened";
import { cn } from "@/lib/utils";

const RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
export const GREEN_BUTTON = cn(
  "inline-flex min-h-14 w-full items-center justify-center gap-2.5 rounded-[10px] bg-[#0b6b4b] px-5 text-[17px] font-bold text-white hover:bg-[#08553b] sm:w-auto",
  RING,
);
const SMALL_BUTTON = cn(
  "inline-flex min-h-12 shrink-0 items-center justify-center rounded-lg border border-border bg-card px-3.5 text-base font-semibold hover:border-primary",
  RING,
);
const LINE = "flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-border p-2.5 pl-3.5 print:hidden";

/** The channel for everyone (spec 053). No link in the site settings: nothing about it is shown. */
export function useChannel() {
  const { site } = useSite();
  const [opened, open] = useOpened("moc:channel");
  return { link: site.whatsappChannel, opened, open };
}

/** `noreferrer`: WhatsApp is not told which page the person came from. */
export function ChannelLink({ className, children }: { className?: string; children: React.ReactNode }) {
  const { link, open } = useChannel();
  if (!link) return null;
  return (
    <a href={link} target="_blank" rel="noopener noreferrer" onClick={open} className={className}>
      {children}
    </a>
  );
}

/** The large box, at most once on a page. After it was used on this phone only a line stays. */
export function ChannelBox({ title }: { title?: string }) {
  const t = useTranslations("channel");
  const { link, opened } = useChannel();
  if (!link) return null;
  if (opened) {
    return (
      <div className={LINE}>
        <Check className="h-5 w-5 shrink-0 text-success" strokeWidth={3} aria-hidden="true" />
        <p role="status" className="min-w-0 flex-1 basis-32 font-semibold">
          {t("opened")}
        </p>
        <ChannelLink className={SMALL_BUTTON}>{t("again")}</ChannelLink>
      </div>
    );
  }
  return (
    <section className="space-y-3 rounded-[14px] bg-[#e3f1eb] p-4 dark:bg-emerald-950/40 print:hidden">
      <div className="flex items-start gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#0b6b4b] text-white">
          <MessageCircle className="h-6 w-6" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h2 className={SECTION_TITLE}>{title ?? t("title")}</h2>
          <p>{t("text")}</p>
        </div>
      </div>
      <ChannelLink className={GREEN_BUTTON}>
        <MessageCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
        {t("follow")}
      </ChannelLink>
      <p className="text-muted-foreground">{t("private")}</p>
    </section>
  );
}

/** One quiet line for pages where people look at something else. */
export function ChannelLine({ text }: { text: "live" | "results" | "me" }) {
  const t = useTranslations("channel");
  const { link } = useChannel();
  if (!link) return null;
  return (
    <div className={LINE}>
      <MessageCircle className="h-5 w-5 shrink-0 text-success" aria-hidden="true" />
      <p className="min-w-0 flex-1 basis-40">{t(`line.${text}`)}</p>
      <ChannelLink className={SMALL_BUTTON}>{t("short")}</ChannelLink>
    </div>
  );
}
