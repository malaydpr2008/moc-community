"use client";

import { ChevronLeft, ChevronRight, type LucideIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, DARK, INPUT, LINE } from "@/components/domain/news/bits";
import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** The parts that all pages of one event in the workspace share (spec 039). Black is for staff. */

export const TITLE = "break-words font-heading text-[28px] font-bold leading-9";
export const PART = "font-heading text-xl font-bold leading-7";
export const SOFT = "rounded-xl bg-secondary p-3.5";
const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
export const SMALL = "min-h-12 px-4";

export type Look = "dark" | "line";

const LOOKS: Record<Look, string> = { dark: DARK, line: LINE };

type Common = { look?: Look; icon?: LucideIcon; children: React.ReactNode; className?: string };

function Inside({ icon: Icon, children }: Pick<Common, "icon" | "children">) {
  return (
    <>
      {Icon && <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />}
      <span className="min-w-0 break-words leading-5">{children}</span>
    </>
  );
}

export function Do({
  look = "line",
  icon,
  children,
  className,
  ...rest
}: Common & Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "className" | "children">) {
  return (
    <button type="button" {...rest} className={cn(BUTTON, SMALL, LOOKS[look], className)}>
      <Inside icon={icon}>{children}</Inside>
    </button>
  );
}

export function Go({ href, look = "line", icon, children, className, label }: Common & { href: string; label?: string }) {
  return (
    <Link href={href} aria-label={label} className={cn(BUTTON, SMALL, LOOKS[look], className)}>
      <Inside icon={icon}>{children}</Inside>
    </Link>
  );
}

export type Mood = "live" | "warn" | "ok" | "calm";
const MOODS: Record<Mood, string> = {
  live: "bg-primary text-primary-foreground",
  warn: "bg-accent text-accent-foreground",
  ok: "bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100",
  calm: "bg-secondary",
};

export function Mark({ mood = "calm", children }: { mood?: Mood; children: React.ReactNode }) {
  return (
    <span className={cn("inline-block shrink-0 rounded-md px-2 py-0.5 text-[15px] font-bold leading-6", MOODS[mood])}>
      {children}
    </span>
  );
}

export function PageHead({
  title,
  sub,
  back,
  children,
}: {
  title: React.ReactNode;
  sub?: React.ReactNode;
  back?: { href: string; label: string };
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2.5 print:hidden">
      <div className="flex min-w-0 flex-[1_1_240px] items-start">
        {back && (
          <Link
            href={back.href}
            aria-label={back.label}
            className={cn("-ml-3 inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg hover:bg-secondary", FOCUS)}
          >
            <ChevronLeft className="h-6 w-6" aria-hidden="true" />
          </Link>
        )}
        <div className="min-w-0 py-1">
          <h1 className={TITLE}>{title}</h1>
          {sub && <p className="break-words text-muted-foreground">{sub}</p>}
        </div>
      </div>
      {children}
    </div>
  );
}

export interface Tab {
  key: string;
  text: string;
  href: string;
}

/** The parts of one page. On a small phone the row can be moved sideways, and nothing is cut off. */
export function Tabs({ label, tabs, on }: { label: string; tabs: readonly Tab[]; on: string }) {
  const lit = React.useRef<HTMLAnchorElement>(null);
  React.useEffect(() => {
    const row = lit.current?.parentElement;
    if (row && lit.current) row.scrollLeft = lit.current.offsetLeft - row.offsetLeft - 16;
  }, [on]);
  return (
    <nav aria-label={label} className="flex overflow-x-auto border-b border-border sm:gap-x-3 print:hidden">
      {tabs.map((tab) => (
        <Link
          key={tab.key}
          ref={tab.key === on ? lit : undefined}
          href={tab.href}
          scroll={false}
          aria-current={tab.key === on ? "page" : undefined}
          className={cn(
            "inline-flex min-h-12 min-w-12 shrink-0 items-center whitespace-nowrap justify-center border-b-[3px] px-1.5 font-bold max-sm:flex-auto sm:px-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring",
            tab.key === on ? "border-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
          )}
        >
          {tab.text}
        </Link>
      ))}
    </nav>
  );
}

export function Pick({
  label,
  value,
  onChange,
  options,
  className,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: readonly { value: string; text: string }[];
  className?: string;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className={cn(INPUT, "min-h-12 min-w-0 truncate font-semibold", className)}
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.text}
        </option>
      ))}
    </select>
  );
}

export function Rows({ children, className }: { children: React.ReactNode; className?: string }) {
  return <ul className={cn("divide-y divide-border", className)}>{children}</ul>;
}

function RowText({ title, children, wide = false }: { title: React.ReactNode; children?: React.ReactNode; wide?: boolean }) {
  return (
    <span className={cn("min-w-0", wide ? "flex-[1_1_13rem]" : "flex-1")}>
      <span className="block break-words text-[17px] font-bold leading-6">{title}</span>
      {children && <span className="block break-words leading-6 text-muted-foreground">{children}</span>}
    </span>
  );
}

/** One line that opens something. */
export function OpenRow({
  href,
  title,
  children,
  before,
  after,
}: {
  href: string;
  title: React.ReactNode;
  children?: React.ReactNode;
  before?: React.ReactNode;
  after?: React.ReactNode;
}) {
  return (
    <li>
      <Link href={href} className={cn("group flex min-h-16 items-center gap-3 py-2 hover:bg-secondary/60", FOCUS)}>
        {before}
        <RowText title={title}>{children}</RowText>
        {after}
        <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
      </Link>
    </li>
  );
}

/** One line with its own control at the end. */
export function PlainLine({ title, children, end }: { title: React.ReactNode; children?: React.ReactNode; end?: React.ReactNode }) {
  return (
    <li className="flex min-h-16 flex-wrap items-center gap-x-3 gap-y-2 py-2">
      <RowText title={title} wide={Boolean(end)}>
        {children}
      </RowText>
      {end}
    </li>
  );
}

/** How many, in a square before a line. */
export function Many({ n, hot = false }: { n: number | string; hot?: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex h-10 min-w-10 shrink-0 items-center justify-center rounded-[10px] px-1.5 text-lg font-bold tabular-nums",
        hot ? "bg-primary text-primary-foreground" : "bg-secondary",
      )}
    >
      {n}
    </span>
  );
}

export function Waits({ what }: { what?: string }) {
  const t = useTranslations("desk");
  return (
    <div aria-busy="true" className="space-y-3">
      <span className="sr-only">{what ?? t("loading")}</span>
      <div className="h-10 w-1/2 animate-pulse rounded-xl bg-secondary" />
      <LoadingBox className="h-64 rounded-xl bg-secondary" />
    </div>
  );
}

export function Nothing({ children }: { children: React.ReactNode }) {
  return <p className={cn(SOFT, "p-5")}>{children}</p>;
}

export function useOnPhone(): boolean {
  const [small, setSmall] = React.useState(false);
  React.useEffect(() => {
    const query = window.matchMedia("(max-width: 639px)");
    const look = () => setSmall(query.matches);
    look();
    query.addEventListener("change", look);
    return () => query.removeEventListener("change", look);
  }, []);
  return small;
}
