import { Trophy } from "lucide-react";
import { SectionPlaceholder } from "@/components/domain/section-placeholder";

export default function EventsPage() {
  return (
    <SectionPlaceholder
      titleKey="eventsTitle"
      descriptionKey="eventsDescription"
      icon={<Trophy className="h-5 w-5" />}
    />
  );
}
