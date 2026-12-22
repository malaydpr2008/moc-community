"use client";

import { LogIn } from "lucide-react";
import { useLocale } from "next-intl";

/** Sign in and come back to ``next`` (a path without the language). */
export function SignInButton({ next, children }: { next: string; children: React.ReactNode }) {
  const prefix = useLocale() === "hi" ? "/hi" : "";
  return (
    <a
      href={`${prefix}/auth/login?next=${encodeURIComponent(prefix + next)}`}
      className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground"
    >
      <LogIn className="h-5 w-5 shrink-0" aria-hidden="true" />
      {children}
    </a>
  );
}
