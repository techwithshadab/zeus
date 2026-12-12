import type { Metadata } from "next";
import { InsuranceOverview } from "@/components/guides/InsuranceOverview";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Home insurance in Illinois · Zeus",
  description: "Official Illinois averages for homeowners, renters and condo insurance, plus the largest home insurers by market share.",
};

export default function InsurancePage() {
  return (
    <main id="main">
      <InsuranceOverview />
    </main>
  );
}
