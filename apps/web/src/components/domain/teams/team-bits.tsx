import { Shield } from "lucide-react";

import { mediaPath } from "@/lib/site/shared";
import { initials } from "@/lib/teams";
import { cn } from "@/lib/utils";

export const btn =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary disabled:opacity-50";
export const input = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";
export const primary =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50";

export function TeamBadge({
  name,
  colour,
  logo,
  size = "md",
}: {
  name: string;
  colour: string;
  logo: string | null | undefined;
  size?: "md" | "lg";
}) {
  const box = size === "lg" ? "h-16 w-16 text-xl" : "h-12 w-12 text-base";
  const src = mediaPath(logo);
  if (src) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt="" className={cn(box, "shrink-0 rounded-xl border border-border object-cover")} />;
  }
  return (
    <span
      aria-hidden
      className={cn(box, "flex shrink-0 items-center justify-center rounded-xl font-bold text-white")}
      style={{ backgroundColor: colour || "#64748b" }}
    >
      {initials(name) || <Shield className="h-5 w-5" />}
    </span>
  );
}
