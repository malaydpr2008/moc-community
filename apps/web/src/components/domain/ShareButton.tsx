"use client";

import { Check, MessageCircle, Share2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useSite } from "@/components/domain/site-provider";
import { Button } from "@/components/ui/button";
import { shareMessage } from "@/lib/share-text";
import { sitePlatformLine } from "@/lib/site/shared";
import { cn } from "@/lib/utils";

interface ShareButtonProps {
  title: string;
  text?: string;
  path?: string;
  className?: string;
  variant?: "outline" | "default" | "ghost";
  showWhatsApp?: boolean;
  /** "hero": white on the colored block. "invite": a strong WhatsApp button first. */
  look?: "plain" | "hero" | "invite";
}

const HERO_LOOK =
  "border-2 border-white bg-transparent text-white hover:bg-white/15 hover:text-white focus-visible:ring-white dark:border-white dark:bg-transparent dark:text-white dark:hover:bg-white/15";

const WHATSAPP_LOOK = {
  plain:
    "border-emerald-300 text-emerald-700 hover:bg-emerald-50 hover:text-emerald-800 dark:border-emerald-800 dark:text-emerald-300 dark:hover:bg-emerald-950/60",
  hero: HERO_LOOK,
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
  const locale = useLocale();
  const line = sitePlatformLine(useSite().site, locale);
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  function getLocalizedPath(rawPath: string): string {
    const normalized = rawPath.startsWith("/") ? rawPath : `/${rawPath}`;
    if (locale === "hi" && normalized !== "/hi" && !normalized.startsWith("/hi/")) {
      return normalized === "/" ? "/hi" : `/hi${normalized}`;
    }
    return normalized;
  }

  function getShareUrl(): string {
    if (typeof window !== "undefined") {
      if (path) {
        const origin = window.location.origin.replace(/\/+$/, "");
        return `${origin}${getLocalizedPath(path)}`;
      }
      return window.location.href;
    }
    const base =
      process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/+$/, "") ||
      "https://community.malayonlineclasses.in";
    if (!path) return locale === "hi" ? `${base}/hi` : base;
    return `${base}${getLocalizedPath(path)}`;
  }

  async function handleShare() {
    const url = getShareUrl();
    // The link goes in its own field, which every phone puts after the text.
    const shareText = shareMessage({ title, text, line });

    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      try {
        await navigator.share({ title, text: shareText, url });
        return;
      } catch (err) {
        // User cancelled native share sheet; do not show error
        if (err instanceof Error && err.name === "AbortError") {
          return;
        }
      }
    }

    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url);
      } else {
        const input = document.createElement("input");
        input.value = url;
        document.body.appendChild(input);
        input.select();
        document.execCommand("copy");
        document.body.removeChild(input);
      }
      setCopied(true);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setCopied(false), 2500);
    } catch {
      // Ignore clipboard failure in restricted contexts
    }
  }

  function handleWhatsApp() {
    const url = getShareUrl();
    const message = shareMessage({ title, text, line, url });
    const waUrl = `https://wa.me/?text=${encodeURIComponent(message)}`;
    window.open(waUrl, "_blank", "noopener,noreferrer");
  }

  return (
    <div className={`inline-flex flex-wrap items-center gap-2 print:hidden ${look === "invite" ? "max-sm:flex [&>button:last-child]:order-first max-sm:[&>button]:flex-1" : ""} ${className ?? ""}`}>
      <Button
        type="button"
        variant={variant}
        size="sm"
        onClick={() => void handleShare()}
        aria-label={t("shareAriaLabel")}
        className={cn("min-h-12 gap-1.5 text-base", look === "hero" && HERO_LOOK)}
      >
        {copied ? (
          <>
            <Check className={cn("h-4 w-4", look !== "hero" && "text-emerald-600 dark:text-emerald-400")} />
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
          onClick={handleWhatsApp}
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
