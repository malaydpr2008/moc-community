"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

/** Why a save was not taken, in plain words. */
export function useSaveProblem(): (code: string) => string {
  const t = useTranslations("requests");
  return React.useCallback(
    (code) => t(/^[a-z0-9_]+$/i.test(code) && t.has(`syncErrorCode.${code}`) ? `syncErrorCode.${code}` : "syncErrorCode.generic"),
    [t],
  );
}
