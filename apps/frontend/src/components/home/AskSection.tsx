"use client";

import { openChat } from "../chat/LetsChat";
import { HomeForm } from "../HomeForm";

export const SUGGESTED = [
  "Is radon a problem in Portage Park?",
  "What should I ask the landlord before I sign?",
  "Do I need sewer backup coverage?",
  "What's normal for renters insurance here?",
];

const FAQ = [
  { q: "What's the “bolt of clarity”?", a: "The first thing every neighborhood report and answer tells you: the one action that matters most. If you only do one thing, do that." },
  { q: "Is the insurance number a quote?", a: "No. It's an average for the area. Use it to know what's normal, then get real quotes." },
  { q: "What is radon, and should I worry?", a: "A gas from the soil that you can't see or smell. It's common in Illinois and easy to test for. A high area doesn't mean your home is high; a test tells you, and fixing a high result is routine." },
  { q: "Where does the data come from?", a: "The City of Chicago Data Portal (311 requests, building violations, the scofflaw list), Cook County Assessor records, EPA and Illinois radon results, and published insurance averages. Every answer links its sources." },
  { q: "Does Zeus replace an inspector or a lawyer?", a: "No. Zeus helps you know what to ask and what to look at. For a purchase, hire a licensed inspector; for a legal problem, talk to a lawyer or a tenant rights group." },
];

export function AskSection() {
  return (
    <section id="ask" aria-labelledby="ask-heading" className="py-12 sm:py-20">
      <div className="mx-auto max-w-[1320px] px-5">
        <div className="overflow-hidden rounded-[34px] bg-[linear-gradient(180deg,#8FB6DE,#CFE2F4_50%,#F3EEE5)] p-3 sm:p-10">
          <div className="grid gap-10 rounded-[28px] bg-paper/95 p-6 sm:p-12 lg:grid-cols-[5fr_7fr]">
            <div>
              <h2 id="ask-heading" className="disp text-[clamp(48px,6vw,88px)]">
                Ask Zeus
              </h2>
              <p className="mt-4 mb-6 text-lg text-soft">
                Prefer to talk it through? Press <b className="text-ink">Let&apos;s chat</b> at the bottom-right and ask out loud or type. Every
                answer starts with your next step.
              </p>
              <ul className="mb-6 grid gap-2" aria-label="Suggested questions">
                {SUGGESTED.map((q) => (
                  <li key={q}>
                    <button
                      type="button"
                      onClick={() => openChat({ question: q })}
                      aria-haspopup="dialog"
                      className="w-full rounded-[14px] bg-bg px-4 py-3 text-left text-[15.5px] hover:bg-seg"
                    >
                      <span className="mr-1 font-extrabold text-goldtx" aria-hidden="true">
                        “
                      </span>
                      {q}
                    </button>
                  </li>
                ))}
              </ul>
              <p className="text-sm text-soft">
                Voice input works in browsers that support it. Your microphone is only used while voice input is switched on.
              </p>
            </div>
            <div>
              <div className="rounded-[20px] border border-line bg-white p-5">
                <h3 className="text-lg font-bold">Ask about a specific address</h3>
                <HomeForm />
              </div>
              <div className="mt-6">
                {FAQ.map((f, i) => (
                  <details key={f.q} open={i === 0} className="border-b border-line py-4">
                    <summary className="cursor-pointer text-lg font-bold">{f.q}</summary>
                    <p className="mt-3 text-base text-soft">{f.a}</p>
                  </details>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
