import type { Metadata } from "next";
import { WalkThrough } from "@/components/guides/WalkThrough";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Walk-through checklist · Zeus",
  description: "A room-by-room checklist for seeing a Chicago apartment or home, for renting or buying.",
};

export default function ChecklistPage() {
  return (
    <main id="main">
      <WalkThrough />
    </main>
  );
}
