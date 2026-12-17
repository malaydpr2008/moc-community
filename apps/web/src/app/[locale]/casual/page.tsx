import { Gamepad2 } from "lucide-react";
import { SectionPlaceholder } from "@/components/domain/section-placeholder";

export default function CasualPage() {
  return (
    <SectionPlaceholder
      titleKey="casualTitle"
      descriptionKey="casualDescription"
      icon={<Gamepad2 className="h-5 w-5" />}
    />
  );
}
