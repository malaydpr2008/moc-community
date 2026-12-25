import * as React from "react";
import { ChevronRight } from "lucide-react";

import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

export const PAGE_TITLE = "font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]";
export const SECTION_TITLE = "font-heading text-[19px] font-bold lg:text-[22px]";
/** The title of one card in the list of an event day. */
export const CARD_TITLE = "break-words font-heading text-[20px] font-extrabold leading-[27px]";
/** A calm box that says there is nothing here yet. */
export const NOTHING_BOX = "rounded-xl bg-secondary p-5 text-base";

/** The list of the public pages since spec 038: thin lines and no boxes, the whole row opens. */
export function PlainList({ children, className }: { children: React.ReactNode; className?: string }) {
  return <ul className={cn("divide-y divide-border", className)}>{children}</ul>;
}

export function PlainRow({
  href,
  title,
  children,
  right,
}: {
  href: string;
  title: React.ReactNode;
  /** The second line. */
  children?: React.ReactNode;
  right?: React.ReactNode;
}) {
  return (
    <li>
      <Link
        href={href}
        className="group flex min-h-14 items-center gap-3 py-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className="min-w-0 flex-1">
          <span className="block break-words text-[17px] font-semibold leading-6 group-hover:text-primary">
            {title}
          </span>
          {children && <span className="block break-words text-base text-muted-foreground">{children}</span>}
        </span>
        {right ?? <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />}
      </Link>
    </li>
  );
}

export const TEXT_LINK =
  "inline-flex min-h-12 items-center gap-2 text-base font-semibold text-primary underline underline-offset-4 hover:text-primary-strong";

/** A plain underlined link with a full-size touch area. */
export function TextLink({
  href,
  children,
  className,
}: {
  href: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Link href={href} className={cn(TEXT_LINK, className)}>
      {children}
    </Link>
  );
}

/** The strong colored block at the top of a page, from edge to edge without making the page wider. */
export function Hero({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <section
      className={cn(
        "-mt-5 bg-hero py-6 text-white shadow-[0_0_0_100vmax_var(--hero)] [clip-path:inset(0_-100vmax)] lg:-mt-8 lg:py-9",
        className,
      )}
    >
      {children}
    </section>
  );
}

export const HERO_BUTTON =
  "inline-flex min-h-13 items-center justify-center rounded-[10px] bg-white px-6 text-[17px] font-bold text-[#b93a0b] hover:bg-[#fdf0e8] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-hero";
