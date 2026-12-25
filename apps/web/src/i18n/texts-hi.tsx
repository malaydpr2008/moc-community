"use client";

import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";

import messages from "../../messages/hi.json";
import { COMMUNITY_TIME_ZONE } from "@/lib/events/dates";

export default function HindiTexts({ children }: { children: ReactNode }) {
  return (
    <NextIntlClientProvider locale="hi" messages={messages} timeZone={COMMUNITY_TIME_ZONE}>
      {children}
    </NextIntlClientProvider>
  );
}
