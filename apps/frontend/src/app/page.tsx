import { AskSection } from "@/components/home/AskSection";
import { Covers } from "@/components/home/Covers";
import { Hero } from "@/components/home/Hero";
import { Neighborhoods } from "@/components/home/Neighborhoods";
import { Rules } from "@/components/home/Rules";
import { WalkThrough } from "@/components/home/WalkThrough";
import { Why } from "@/components/home/Why";

export const dynamic = "force-dynamic";

export default function Home() {
  return (
    <main id="main">
      <Hero />
      <Covers />
      <Neighborhoods />
      <Why />
      <WalkThrough />
      <Rules />
      <AskSection />
    </main>
  );
}
