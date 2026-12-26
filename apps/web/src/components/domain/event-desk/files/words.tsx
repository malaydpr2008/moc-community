"use client";

import type { FileChange, FileNote } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import { useCallback } from "react";

export interface FileWords {
  /** "Mobile number" for `phone`. */
  field: (name: string) => string;
  note: (note: FileNote) => string;
  change: (change: FileChange) => string;
  /** Why a line was not taken. */
  why: (code: string) => string;
  /** "Sheet Men, line 14". */
  place: (line: { sheet: string; line: number }) => string;
}

/** The server gives codes; here they become sentences. A code this app does not know yet stays readable. */
export function useFileWords(): FileWords {
  const t = useTranslations("desk.files");
  const field = useCallback((name: string) => (t.has(`field.${name}`) ? t(`field.${name}`) : name.replaceAll("_", " ")), [t]);
  const note = useCallback(
    (n: FileNote) => {
      if (!t.has(`note.${n.code}`)) return [n.code.replaceAll("_", " "), n.value].filter(Boolean).join(": ");
      return t(`note.${n.code}`, {
        what: n.what ? field(n.what) : "",
        value: n.value ?? "",
        date: n.date ?? "",
        count: n.count ?? 0,
        limit: n.limit ?? 0,
        names: (n.names ?? []).join(", "),
      });
    },
    [t, field],
  );
  const change = useCallback(
    (c: FileChange) => {
      const what = field(c.what);
      if (!c.was && !c.will) return t("change.only", { what });
      return c.was ? t("change.both", { what, was: c.was, will: c.will }) : t("change.first", { what, will: c.will });
    },
    [t, field],
  );
  const why = useCallback((code: string) => (t.has(`why.${code}`) ? t(`why.${code}`) : t("why.not_understood")), [t]);
  const place = useCallback(
    (l: { sheet: string; line: number }) => (l.sheet ? t("place.sheet", { sheet: l.sheet, line: l.line }) : t("place.line", { line: l.line })),
    [t],
  );
  return { field, note, change, why, place };
}
