import * as React from "react";

import { cn } from "@/lib/utils";

// Without "image/*": the iPhone then hands over a JPEG instead of its own format.
const PHOTOS = "image/jpeg,image/png,image/webp";

/** A button that opens the camera app of the phone (one photo at a time), or the gallery. */
export function PhotoInput({
  camera = false,
  several = false,
  onPick,
  className,
  children,
}: {
  camera?: boolean;
  several?: boolean;
  onPick: (files: File[]) => void;
  className: string;
  children: React.ReactNode;
}) {
  return (
    <label className={cn(className, "cursor-pointer focus-within:ring-2 focus-within:ring-ring")}>
      <input
        type="file"
        accept={PHOTOS}
        multiple={several}
        {...(camera ? { capture: "environment" as const } : {})}
        onChange={(e) => {
          const files = [...(e.currentTarget.files ?? [])];
          e.currentTarget.value = "";
          if (files.length) onPick(files);
        }}
        className="sr-only"
      />
      {children}
    </label>
  );
}
