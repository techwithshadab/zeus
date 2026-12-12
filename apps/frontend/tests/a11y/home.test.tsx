import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import Home from "@/app/page";
import { JourneyWorkspace } from "@/components/chat/JourneyWorkspace";
import { STORAGE_KEY } from "@/components/home/WalkThrough";
import { expectNoAxeViolations, renderPage } from "./helpers";

describe("Home sections", () => {
  it("lists insurers by market share with a visible not-a-recommendation rule", async () => {
    renderPage(<Home />);
    const table = await screen.findByRole("table", { name: /largest homeowners insurers/i }, { timeout: 3000 });
    expect(within(table).getAllByRole("row").length).toBeGreaterThan(1);
    expect(screen.getByText(/by illinois market share.*not a recommendation/i)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\bbest\b insurer|cheapest insurer/i);
  });

  it("has the reference information architecture and no 'unofficial' wording", async () => {
    renderPage(<Home />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of ["What we cover", "Neighborhoods", "Checklist", "Chicago rules", "Ask Zeus"]) {
      expect(within(nav).getByRole("link", { name: label })).toBeTruthy();
    }
    expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(/your first chicago home,\s*a bolt of clarity/i);
    for (const h of [/what zeus covers/i, /chicago\s*neighborhoods/i, /why zeus/i, /the walk-through/i, /chicago rules\s*worth knowing/i, /^ask zeus$/i]) {
      expect(screen.getByRole("heading", { level: 2, name: h })).toBeTruthy();
    }
    expect(screen.getByRole("button", { name: /let's chat/i })).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/unofficial|independent|not affiliated|\bfree\b(?! lead)/i);
    expect(document.body.textContent).toMatch(/General information, not legal, insurance or inspection advice/);
    await screen.findByRole("table", { name: /Average (homeowners|renters) insurance/i }, { timeout: 3000 });
    await expectNoAxeViolations();
  });

  it("insurance table toggles Homeowners/Renters and says 'Averages, not quotes'", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    const table = await screen.findByRole("table", { name: /Average (homeowners|renters) insurance/i }, { timeout: 3000 });
    expect(within(table).getAllByRole("row")).toHaveLength(78); // header + 77 areas
    expect(screen.getByText("Averages, not quotes")).toBeTruthy();
    expect(within(table).getAllByText(/\/yr$/).length).toBe(77);
    const renters = screen.getByRole("button", { name: "Renters" });
    await user.click(renters);
    expect(renters.getAttribute("aria-pressed")).toBe("true");
    expect(within(table).getAllByText(/\/mo$/).length).toBe(77);
  });

  it("opens a community area's home report in an accessible drawer, starting with the bolt of clarity", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    await user.selectOptions(screen.getByLabelText("Community area"), "4");
    const openBtn = screen.getByRole("button", { name: "Open home report" });
    await user.click(openBtn);
    const dialog = await screen.findByRole("dialog", { name: "Lincoln Square" });
    await within(dialog).findByTestId("bolt-card", {}, { timeout: 3000 });
    // Bolt of clarity comes first in the report body.
    const firstCard = dialog.querySelector("[aria-busy] > *");
    expect(firstCard?.getAttribute("data-testid")).toBe("bolt-card");
    // Live conditions: radon shown as moderate, with retrieval time and sources.
    const live = within(dialog).getByRole("heading", { name: /Live conditions: Lincoln Square/ }).closest("section")!;
    expect(live.textContent).toMatch(/Radon/);
    expect(live.textContent).toMatch(/Moderate level/);
    expect(live.textContent).toMatch(/Checked /);
    expect(within(live).getAllByRole("link").length).toBeGreaterThan(0);
    expect(document.activeElement && dialog.contains(document.activeElement)).toBe(true);
    await expectNoAxeViolations();

    // Renting/Buying toggle reloads the report.
    await user.click(within(dialog).getByRole("button", { name: "Buying" }));
    await waitFor(() => expect(within(dialog).getByTestId("bolt-card").textContent).toMatch(/inspection/i));

    // Escape closes and returns focus to the opener.
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.activeElement).toBe(openBtn);
  });

  it("walk-through: toggle, ticks persist in localStorage, copy and start over", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    const section = screen.getByRole("heading", { name: /the walk-through/i }).closest("section")!;
    const first = within(section).getByRole("checkbox", { name: /front door and deadbolt/i });
    await user.click(first);
    expect(JSON.parse(localStorage.getItem(STORAGE_KEY)!).ticks.rent).toMatchObject({ g0i0: true });
    expect(within(section).getByText(/1 of 13 checked/)).toBeTruthy();

    await user.click(within(section).getByRole("button", { name: "Buying" }));
    expect(within(section).getByRole("checkbox", { name: /sump pump/i })).toBeTruthy();
    await user.click(within(section).getByRole("button", { name: "Renting" }));
    expect((within(section).getByRole("checkbox", { name: /front door and deadbolt/i }) as HTMLInputElement).checked).toBe(true);

    await user.click(within(section).getByRole("button", { name: "Copy my list" }));
    expect(await navigator.clipboard.readText()).toContain("[x] Front door and deadbolt lock properly");
    await user.click(within(section).getByRole("button", { name: "Start over" }));
    expect((within(section).getByRole("checkbox", { name: /front door and deadbolt/i }) as HTMLInputElement).checked).toBe(false);
  });

  it("rules cards each name their rule", () => {
    renderPage(<Home />);
    const list = screen.getByRole("list", { name: "Chicago rules" });
    const cards = within(list).getAllByRole("listitem");
    expect(cards.length).toBeGreaterThan(5);
    for (const c of cards) expect(c.textContent).toMatch(/Rule:/);
  });

  it("a suggested question opens Let's chat and streams an answer with a next step and live conditions", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    await user.click(screen.getByRole("button", { name: /Is radon a problem in Portage Park/ }));
    const dialog = await screen.findByRole("dialog", { name: /let's chat/i });
    await within(dialog).findByRole("button", { name: "Helpful" }, { timeout: 5000 });
    expect(within(dialog).getByTestId("bolt-card").textContent).toMatch(/test for radon/i);
    expect(within(dialog).getByText("AI-generated")).toBeTruthy();
    await expectNoAxeViolations();
  });

  it("the floating button is hidden inside the Journey workspace", () => {
    (globalThis as unknown as { __pathname: string }).__pathname = "/journeys/renter";
    renderPage(<JourneyWorkspace journey="renter" />);
    expect(screen.queryByRole("button", { name: /let's chat/i })).toBeNull();
  });
});
