import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import AboutPage from "@/app/about/page";
import Home from "@/app/page";
import { AssistantMessage } from "@/components/chat/AssistantMessage";
import { JourneyWorkspace } from "@/components/chat/JourneyWorkspace";
import { DEGRADED_ADDRESS_ID, DEGRADED_DAYS } from "@/mocks/fixtures";
import { expectNoAxeViolations, renderPage } from "./helpers";

const pushed = () => (globalThis as unknown as { __pushed: string[] }).__pushed;

async function answerFinished() {
  await screen.findByRole("button", { name: "Helpful" }, { timeout: 5000 });
}

describe("Home", () => {
  it("has no axe violations", async () => {
    renderPage(<Home />);
    await expectNoAxeViolations();
  });

  it("supports a keyboard-only flow: resolve-as-you-type → pick candidate → choose Journey → start", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    // The address form lives in the Ask Zeus section.
    const box = screen.getByRole("combobox", { name: /address or a question/i });
    await user.click(box);
    await user.keyboard("1500 W Sample");
    const list = await screen.findByRole("listbox", {}, { timeout: 3000 });
    await waitFor(() => expect(within(list).getAllByRole("option")).toHaveLength(2));
    expect(screen.getByText(/several places match/i)).toBeTruthy();
    expect(box.getAttribute("aria-expanded")).toBe("true");
    await expectNoAxeViolations(); // with the listbox open

    await user.keyboard("{ArrowDown}");
    expect(box.getAttribute("aria-activedescendant")).toMatch(/-0$/);
    await user.keyboard("{ArrowDown}{Enter}");
    expect((box as HTMLInputElement).value).toBe("1500 W Sample Ct");
    expect(screen.getByText("Property:").closest("p")!.textContent).toMatch(/Lower West Side · Ward 25/);

    // Submitting without a Journey shows an error and moves focus to the choices.
    await user.keyboard("{Enter}");
    expect(screen.getByRole("alert").textContent).toMatch(/choose what brings you here/i);
    expect(document.activeElement?.id).toBe("journey-buyer");

    await user.keyboard("{ArrowDown}"); // radio group: moves to "renter"
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(document.activeElement?.id).toBeDefined();
    expect(pushed().at(-1)).toMatch(/^\/journeys\/renter\?address_id=addr-1500-w-sample-ct&/);
  });
});

describe("About", () => {
  it("has no axe violations and states the key limits", async () => {
    renderPage(<AboutPage />);
    expect(screen.getAllByText(/not legal, insurance or inspection advice/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: /no paid placement/i })).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/unofficial|independent|not affiliated/i);
    await expectNoAxeViolations();
  });
});

describe("Journey workspace", () => {
  it("streams a property answer with panels, footnotes, labels and the degraded banner", async () => {
    renderPage(
      <JourneyWorkspace
        journey="buyer"
        initialQuestion="Tell me about 2210 S Fixture Blvd"
        initialAddress={{ address_id: DEGRADED_ADDRESS_ID, label: "2210 S Fixture Blvd" }}
      />,
    );
    await answerFinished();
    expect(screen.getByText("AI-generated")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Property Dossier" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /Area Profile: McKinley Park/ })).toBeTruthy();
    expect(screen.getByRole("heading", { name: /before you make an offer/i })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: /^Source \d$/ }).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Official source").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Taxpayer of record/).length).toBeGreaterThan(0);
    // Every answer starts with the bolt of clarity.
    const answer = screen.getByRole("article", { name: "Zeus's answer" });
    expect(within(answer).getByTestId("bolt-card").textContent).toMatch(/your next step/i);
    expect(screen.getByRole("heading", { name: /Live conditions: McKinley Park/ })).toBeTruthy();
    const banner = screen.getByText(/Some City data may be out of date/).closest("[role=status]")!;
    expect(banner.textContent).toMatch(new RegExp(`City data on Building Violations last updated ${DEGRADED_DAYS} days ago`));
    // Streamed text region is polite and no longer busy.
    const live = document.querySelector("[aria-live=polite][aria-busy]")!;
    expect(live.getAttribute("aria-busy")).toBe("false");
    await expectNoAxeViolations();
  });

  it("renders the emergency banner above everything", async () => {
    renderPage(<JourneyWorkspace journey="renter" initialQuestion="I smell gas in my apartment" />);
    await answerFinished();
    const root = document.getElementById("emergency-root")!;
    const alert = within(root).getByRole("alert");
    expect(alert.textContent).toMatch(/call 911/i);
    expect(within(alert).getByRole("link", { name: "Call 911" }).getAttribute("href")).toBe("tel:911");
    expect(document.activeElement).toBe(alert);
    await expectNoAxeViolations();
  });

  it("shows crime facts only with the caveat and no comparisons", async () => {
    renderPage(
      <JourneyWorkspace
        journey="renter"
        initialQuestion="Is it safe around here?"
        initialAddress={{ address_id: "addr-4821-n-example", label: "4821 N Example Ave" }}
      />,
    );
    await answerFinished();
    const caveat = screen.getByTestId("crime-caveat");
    expect(caveat.textContent).toMatch(/We don't rank or compare areas/);
    const panel = caveat.closest("section")!;
    expect(panel.textContent).not.toMatch(/citywide|safer|more dangerous|rank(ed|ing)/i);
    expect(within(panel).getByRole("table")).toBeTruthy();
    await expectNoAxeViolations();
  });

  it("produces a Handoff Packet that can be copied and printed, and accepts a wrong-answer report", async () => {
    const user = userEvent.setup();
    renderPage(
      <JourneyWorkspace
        journey="renter"
        initialQuestion="My landlord won't fix the heat"
        initialAddress={{ address_id: "addr-4821-n-example", label: "4821 N Example Ave" }}
      />,
    );
    await answerFinished();
    expect(screen.getByText(/needs a person or office to act/i)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Copy" }));
    // user-event installs its own clipboard stub; read back what was written.
    expect(await navigator.clipboard.readText()).toContain("No Heat Complaint");
    await user.click(screen.getByRole("button", { name: "Print" }));
    expect(window.print).toHaveBeenCalled();

    const report = screen.getByRole("button", { name: "Report a wrong answer" });
    await user.click(report);
    expect(report.getAttribute("aria-expanded")).toBe("true");
    await user.type(screen.getByLabelText("What looks wrong?"), "The heat dates are wrong");
    await user.click(screen.getByRole("button", { name: "Send report" }));
    await screen.findByText(/a person will review this answer/i);

    await user.click(screen.getByRole("button", { name: "Helpful" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Helpful" }).getAttribute("aria-pressed")).toBe("true"));
    await expectNoAxeViolations();
  });

  it("shows a stream error accessibly and lets you ask again by keyboard", async () => {
    const user = userEvent.setup();
    renderPage(<JourneyWorkspace journey="landlord" initialQuestion="simulate error" />);
    await screen.findByText(/took too long/i, {}, { timeout: 5000 });
    await expectNoAxeViolations();

    await user.click(screen.getByLabelText("Your question"));
    await user.keyboard("What should I check?{Enter}");
    await answerFinished();
    expect(screen.getByRole("heading", { name: /staying compliant/i })).toBeTruthy();
  });
});

describe("Footnote markers", () => {
  it("render as pending until their citation arrives", () => {
    const base = {
      id: "a1", role: "assistant" as const, status: null, stagesSeen: [], panelTypes: [], nextStep: null,
      done: null, error: null, emergency: null, streaming: true, text: "Fact [^c9].",
    };
    const { rerender } = render(<AssistantMessage turn={{ ...base, citations: [] }} />);
    expect(screen.getByText("(source loading)")).toBeTruthy();
    expect(screen.getByRole("article").textContent).not.toContain("[^c9]");
    rerender(
      <AssistantMessage
        turn={{ ...base, citations: [{ id: "c9", title: "Src", url: "https://example.org", trust_level: "official", as_of: "2026-12-01" }] }}
      />,
    );
    expect(screen.queryByText("(source loading)")).toBeNull();
    expect(screen.getByRole("link", { name: "Source 1" })).toBeTruthy();
  });
});
