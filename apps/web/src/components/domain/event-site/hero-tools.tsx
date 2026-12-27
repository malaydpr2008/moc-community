"use client";

import * as React from "react";
import { Check, Download, MessageCircle, Share2 } from "lucide-react";
import { useTranslations } from "next-intl";

import { ChannelLink, GREEN, useWhatsApp } from "@/components/domain/site/whatsapp";
import { useInstall } from "@/components/domain/use-install";
import { useShare, type ShareContent } from "@/components/domain/use-share";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

const TOOL =
  "flex min-h-16 flex-auto flex-col items-center justify-center gap-1 px-1 py-1.5 text-center text-base font-semibold leading-5 text-white hover:bg-white/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-white sm:min-h-13 sm:flex-none sm:flex-row sm:gap-2.5 sm:px-5";

/** The site as an app: at once where the phone allows it, else with a short explanation. Nothing once it is there. */
export function AppButton({ className, children }: { className?: string; children: React.ReactNode }) {
  const t = useTranslations("join");
  const { installed, isIos, canInstall, install } = useInstall();
  const [help, setHelp] = React.useState(false);
  if (installed) return null;
  return (
    <>
      <button type="button" className={className} onClick={() => (canInstall ? void install() : setHelp(true))}>
        {children}
      </button>
      <Sheet open={help} onOpenChange={setHelp}>
        <SheetContent aria-describedby={undefined}>
          <SheetHeader>
            <SheetTitle>{t("appTitle")}</SheetTitle>
          </SheetHeader>
          <ol className="mx-auto w-full max-w-xl list-decimal space-y-2.5 pb-6 pl-6 text-[17px]">
            {(isIos ? (["ios1", "ios2", "ios3"] as const) : (["other1", "other2", "other3"] as const)).map((key) => (
              <li key={key}>{t(key)}</li>
            ))}
          </ol>
        </SheetContent>
      </Sheet>
    </>
  );
}

/**
 * One row under the first block: the app, WhatsApp and share. With a channel, "Follow channel" takes the
 * place of sending on WhatsApp, because two such signs would confuse. It is green until it was opened on this phone.
 */
export function HeroTools({ share, className }: { share: ShareContent | null; className?: string }) {
  const t = useTranslations("join");
  const tShare = useTranslations("share");
  const { installed } = useInstall();
  const { copied, shareNow, whatsapp } = useShare(share ?? { title: "" });
  const tWhatsApp = useTranslations("whatsapp");
  const { channel } = useWhatsApp();

  if (installed && !share && !channel) return null;
  return (
    <div
      className={cn(
        "flex divide-x divide-white/30 overflow-hidden rounded-xl border border-white/40 bg-black/10 sm:w-fit print:hidden",
        className,
      )}
    >
      <AppButton className={TOOL}>
        <Download className="h-6 w-6 shrink-0" aria-hidden="true" />
        {t("app")}
      </AppButton>
      <ChannelLink className={cn(TOOL, !channel?.opened && GREEN)}>
        <MessageCircle className="h-6 w-6 shrink-0" aria-hidden="true" />
        {tWhatsApp("short")}
      </ChannelLink>
      {share && (
        <>
          {!channel && (
            <button type="button" className={TOOL} onClick={whatsapp} aria-label={tShare("whatsappAriaLabel")}>
              <MessageCircle className="h-6 w-6 shrink-0" aria-hidden="true" />
              {tShare("whatsapp")}
            </button>
          )}
          <button type="button" className={TOOL} onClick={() => void shareNow()} aria-label={tShare("shareAriaLabel")}>
            {copied ? (
              <Check className="h-6 w-6 shrink-0" aria-hidden="true" />
            ) : (
              <Share2 className="h-6 w-6 shrink-0" aria-hidden="true" />
            )}
            <span role="status">{tShare(copied ? "copied" : "button")}</span>
          </button>
        </>
      )}
    </div>
  );
}
