"use client";

import dynamic from "next/dynamic";
import type { ReactNode } from "react";

// Each language is a file of its own, which phones and Cloudflare keep. Inside the pages the texts of the whole site
// came along with every page again, and they were more than the rest of it. next.config.ts knows the names.
const English = dynamic(() => import(/* webpackChunkName: "texts-en" */ "./texts-en"));
const Hindi = dynamic(() => import(/* webpackChunkName: "texts-hi" */ "./texts-hi"));

export function Texts({ locale, children }: { locale: string; children: ReactNode }) {
  const Language = locale === "hi" ? Hindi : English;
  return <Language>{children}</Language>;
}
