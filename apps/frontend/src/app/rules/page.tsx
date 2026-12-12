import type { Metadata } from "next";
import { Rules } from "@/components/guides/Rules";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Chicago rules worth knowing · Zeus",
  description: "Deposits, heat, radon disclosure, lead service lines, sewer backup and closing wire fraud, in plain English.",
};

export default function RulesPage() {
  return (
    <main id="main">
      <Rules />
    </main>
  );
}
