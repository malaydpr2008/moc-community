"use client";

import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";

import messages from "../../messages/en.json";
import { COMMUNITY_TIME_ZONE } from "@/lib/events/dates";

export default function EnglishTexts({ children }: { children: ReactNode }) {
  return (
    <NextIntlClientProvider locale="en" messages={messages} timeZone={COMMUNITY_TIME_ZONE}>
      {children}
    </NextIntlClientProvider>
  );
}
