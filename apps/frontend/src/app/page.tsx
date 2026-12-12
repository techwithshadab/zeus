import { Covers } from "@/components/home/Covers";
import { Hero } from "@/components/home/Hero";
import { Neighborhoods } from "@/components/home/Neighborhoods";
import { Tools } from "@/components/home/Tools";

export const dynamic = "force-dynamic";

export default function Home() {
  return (
    <main id="main">
      <Hero />
      <Covers />
      <Neighborhoods />
      <Tools />
    </main>
  );
}
