"use client";

import { Check, MessageCircle, Share2 } from "lucide-react";
import { useTranslations } from "next-intl";

import { useShare } from "@/components/domain/use-share";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface ShareButtonProps {
  title: string;
  text?: string;
  path?: string;
  className?: string;
  variant?: "outline" | "default" | "ghost";
  showWhatsApp?: boolean;
  /** "invite": a strong WhatsApp button first. */
  look?: "plain" | "invite";
}

const WHATSAPP_LOOK = {
  plain:
    "border-emerald-300 text-emerald-700 hover:bg-emerald-50 hover:text-emerald-800 dark:border-emerald-800 dark:text-emerald-300 dark:hover:bg-emerald-950/60",
  invite:
    "border-emerald-700 bg-emerald-700 text-white hover:bg-emerald-800 hover:text-white dark:border-emerald-700 dark:bg-emerald-700 dark:text-white dark:hover:bg-emerald-800",
};

export function ShareButton({
  title,
  text,
  path,
  className,
  variant = "outline",
  showWhatsApp = true,
  look = "plain",
}: ShareButtonProps) {
  const t = useTranslations("share");
  const { copied, shareNow, whatsapp } = useShare({ title, text, path });

  return (
    <div className={`inline-flex flex-wrap items-center gap-2 print:hidden ${look === "invite" ? "max-sm:flex [&>button:last-child]:order-first max-sm:[&>button]:flex-1" : ""} ${className ?? ""}`}>
      <Button
        type="button"
        variant={variant}
        size="sm"
        onClick={() => void shareNow()}
        aria-label={t("shareAriaLabel")}
        className="min-h-12 gap-1.5 text-base"
      >
        {copied ? (
          <>
            <Check className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            <span>{t("copied")}</span>
          </>
        ) : (
          <>
            <Share2 className="h-4 w-4" />
            <span>{t("button")}</span>
          </>
        )}
      </Button>

      {showWhatsApp && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={whatsapp}
          aria-label={t("whatsappAriaLabel")}
          className={cn("min-h-12 gap-1.5 text-base", WHATSAPP_LOOK[look])}
        >
          <MessageCircle className="h-4 w-4" />
          <span>{t(look === "plain" ? "whatsapp" : "whatsappLong")}</span>
        </Button>
      )}
    </div>
  );
}
