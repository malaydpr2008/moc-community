"use client";

import { useLocale } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useSite } from "@/components/domain/site-provider";
import { shareMessage } from "@/lib/share-text";
import { sitePlatformLine } from "@/lib/site/shared";

export interface ShareContent {
  title: string;
  text?: string;
  path?: string;
}

/** Sharing with the phone's own menu (or by copying the link) and with WhatsApp. */
export function useShare({ title, text, path }: ShareContent) {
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

  async function shareNow() {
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

  function whatsapp() {
    const url = getShareUrl();
    const message = shareMessage({ title, text, line, url });
    const waUrl = `https://wa.me/?text=${encodeURIComponent(message)}`;
    window.open(waUrl, "_blank", "noopener,noreferrer");
  }

  return { copied, shareNow, whatsapp };
}
