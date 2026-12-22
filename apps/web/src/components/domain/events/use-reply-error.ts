"use client";

import { useTranslations } from "next-intl";
import { useCallback } from "react";

import { replyCode, type RefusedReply } from "@/lib/events/reply-code";

/**
 * Turns a refused participant-sheet request into a message in the visitor's language: a known
 * code gets its own text from `replyErrorCode`, anything else gets `fallback`. Screens check
 * their own, more specific codes first and use this for the rest.
 */
export function useReplyError() {
  const t = useTranslations("replyErrorCode");
  return useCallback(
    (reply: RefusedReply, fallback: string): string => {
      const code = replyCode(reply);
      return code && t.has(code) ? t(code) : fallback;
    },
    [t],
  );
}
