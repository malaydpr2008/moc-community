"use client";

import { useTranslations } from "next-intl";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

/**
 * Spec 020: one text in two boxes, English and हिंदी. Staff may fill one or both; readers see their
 * language, else the other one. A required text needs at least one box (checked on save).
 */
export function BilingualField({
  id,
  label,
  en,
  hi,
  onEn,
  onHi,
  multiline = false,
  maxLength,
  hint,
  className,
}: {
  id: string;
  label: string;
  en: string;
  hi: string;
  onEn: (value: string) => void;
  onHi: (value: string) => void;
  multiline?: boolean;
  maxLength?: number;
  hint?: string;
  className?: string;
}) {
  const t = useTranslations("bilingual");
  const boxes = [
    { key: "en", lang: "en", text: t("english"), value: en, onChange: onEn },
    { key: "hi", lang: "hi", text: t("hindi"), value: hi, onChange: onHi },
  ];
  return (
    <fieldset className={cn("space-y-1.5", className)}>
      <legend className="text-base font-medium leading-snug">{label}</legend>
      <p className="text-base text-muted-foreground">{hint ?? t("hint")}</p>
      <div className={cn("grid gap-2", !multiline && "sm:grid-cols-2")}>
        {boxes.map((box) => (
          <div key={box.key} className="space-y-1">
            <Label htmlFor={`${id}-${box.key}`} className="text-base text-muted-foreground">
              {box.text}
            </Label>
            {multiline ? (
              <Textarea
                id={`${id}-${box.key}`}
                lang={box.lang}
                rows={3}
                className="text-base"
                maxLength={maxLength}
                value={box.value}
                onChange={(e) => box.onChange(e.target.value)}
              />
            ) : (
              <Input
                id={`${id}-${box.key}`}
                lang={box.lang}
                className="min-h-12 text-base"
                maxLength={maxLength}
                value={box.value}
                onChange={(e) => box.onChange(e.target.value)}
              />
            )}
          </div>
        ))}
      </div>
    </fieldset>
  );
}

/** True when at least one of the two boxes has text. */
export function hasOneOfTwo(en: string, hi: string): boolean {
  return Boolean(en.trim() || hi.trim());
}
