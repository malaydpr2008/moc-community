"use client";

import { LogIn } from "lucide-react";
import { useLocale } from "next-intl";

import { cn } from "@/lib/utils";

/** Sign in and come back to ``next`` (a path without the language). */
export function SignInButton({
  next,
  wide = false,
  children,
}: {
  next: string;
  /** The main button of a step: as wide as the page. */
  wide?: boolean;
  children: React.ReactNode;
}) {
  const prefix = useLocale() === "hi" ? "/hi" : "";
  return (
    <a
      href={`${prefix}/auth/login?next=${encodeURIComponent(prefix + next)}`}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-[10px] bg-primary px-5 py-2 text-center font-bold leading-6 text-primary-foreground hover:bg-primary-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
        wide ? "min-h-13 w-full text-[17px]" : "min-h-12 text-base",
      )}
    >
      <LogIn className="h-5 w-5 shrink-0" aria-hidden="true" />
      {children}
    </a>
  );
}
