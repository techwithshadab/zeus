import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ChecklistPage from "@/app/checklist/page";
import InsurancePage from "@/app/insurance/page";
import Home from "@/app/page";
import RulesPage from "@/app/rules/page";
import { JourneyWorkspace } from "@/components/chat/JourneyWorkspace";
import { officialSummary } from "@/components/guides/InsuranceOverview";
import { STORAGE_KEY } from "@/components/guides/WalkThrough";
import { insuranceAverages } from "@/mocks/fixtures";
import { expectNoAxeViolations, renderPage } from "./helpers";

const BANNED = /unofficial|independent|not affiliated|\bfree\b(?! lead)/i;

describe("Home", () => {
  it("is short, with one primary action and no 'unofficial' wording", async () => {
    renderPage(<Home />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of ["Neighborhoods", "Checklist", "Chicago rules", "Insurance", "How Zeus works"]) {
      expect(within(nav).getByRole("link", { name: label })).toBeTruthy();
    }
    expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(/home stuff, made clear/i);
    const h2s = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(h2s).toEqual(["What Zeus covers", "Explore a neighborhood", "Guides and tools"]);
    // Sentence case, not shouty all-caps headings.
    for (const h of screen.getAllByRole("heading")) expect(h.className).not.toMatch(/uppercase|\bdisp\b/);

    // One primary action: the hero's question box. The floating chat button is left out here.
    const form = screen.getByRole("form", { name: "Ask Zeus" });
    expect(within(form).getByRole("combobox", { name: /ask about an address, zip or neighborhood/i })).toBeTruthy();
    expect(within(form).getAllByRole("radio").map((r) => r.closest("label")!.textContent)).toEqual([
      "Buying",
      "Renting",
      "Landlord",
      "Homeowner",
    ]);
    expect(screen.queryByRole("button", { name: /let's chat/i })).toBeNull();

    // Tools link to their own pages.
    const tools = screen.getByRole("heading", { name: "Guides and tools" }).closest("section")!;
    for (const href of ["/checklist", "/rules", "/insurance", "/about"]) {
      expect(within(tools).getAllByRole("link").some((a) => a.getAttribute("href") === href)).toBe(true);
    }
    // Featured neighborhoods don't repeat identical insurance averages.
    expect(document.body.textContent).not.toMatch(/\$\d/);
    expect(document.body.textContent).not.toMatch(BANNED);
    expect(document.body.textContent).toMatch(/General information, not legal, insurance or inspection advice/);
    await expectNoAxeViolations();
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
    expect(within(dialog).getByRole("link", { name: /open the renting walk-through/i }).getAttribute("href")).toBe("/checklist");
    await expectNoAxeViolations();

    // Renting/Buying toggle reloads the report.
    await user.click(within(dialog).getByRole("button", { name: "Buying" }));
    await waitFor(() => expect(within(dialog).getByTestId("bolt-card").textContent).toMatch(/inspection/i));

    // Escape closes and returns focus to the opener.
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.activeElement).toBe(openBtn);
  });

  it("a featured neighborhood card opens its report", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    await user.click(screen.getByRole("button", { name: /Logan Square/ }));
    const dialog = await screen.findByRole("dialog", { name: "Logan Square" });
    await within(dialog).findByTestId("bolt-card", {}, { timeout: 3000 });
  });

  it("'Ask Zeus about' in a report opens Let's chat and streams an answer starting with the next step", async () => {
    const user = userEvent.setup();
    renderPage(<Home />);
    await user.selectOptions(screen.getByLabelText("Community area"), "15");
    await user.click(screen.getByRole("button", { name: "Open home report" }));
    const report = await screen.findByRole("dialog", { name: "Portage Park" });
    await user.click(await within(report).findByRole("button", { name: /Ask Zeus about Portage Park/ }, { timeout: 3000 }));
    const dialog = await screen.findByRole("dialog", { name: /let's chat/i });
    await within(dialog).findByRole("button", { name: "Helpful" }, { timeout: 5000 });
    expect(within(dialog).getByTestId("bolt-card")).toBeTruthy();
    expect(within(dialog).getByText("AI-generated")).toBeTruthy();
    await expectNoAxeViolations();
  });

  it("the floating button is hidden inside the Journey workspace", () => {
    (globalThis as unknown as { __pathname: string }).__pathname = "/journeys/renter";
    renderPage(<JourneyWorkspace journey="renter" />);
    expect(screen.queryByRole("button", { name: /let's chat/i })).toBeNull();
  });
});

describe("/checklist", () => {
  it("walk-through: toggle, ticks persist in localStorage, copy and start over", async () => {
    (globalThis as unknown as { __pathname: string }).__pathname = "/checklist";
    const user = userEvent.setup();
    renderPage(<ChecklistPage />);
    expect(screen.getByRole("heading", { level: 1, name: /the walk-through/i })).toBeTruthy();
    expect(within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", { name: "Checklist" }).getAttribute("aria-current")).toBe("page");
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
    // Other pages keep the floating chat button.
    expect(screen.getByRole("button", { name: /let's chat/i })).toBeTruthy();
    await expectNoAxeViolations();
  });
});

describe("/rules", () => {
  it("rules cards each name their rule", async () => {
    renderPage(<RulesPage />);
    expect(screen.getByRole("heading", { level: 1, name: /chicago rules worth knowing/i })).toBeTruthy();
    const list = screen.getByRole("list", { name: "Chicago rules" });
    const cards = within(list).getAllByRole("listitem");
    expect(cards.length).toBeGreaterThan(5);
    for (const c of cards) expect(c.textContent).toMatch(/Rule:/);
    expect(document.body.textContent).not.toMatch(BANNED);
    await expectNoAxeViolations();
  });
});

describe("/insurance", () => {
  it("shows official Illinois averages once, web estimates separately, and the insurer directory", async () => {
    renderPage(<InsurancePage />);
    const official = (await screen.findByRole("heading", { name: "Official Illinois averages" })).closest("section")!;
    await within(official).findByText("$1,420", {}, { timeout: 3000 });
    expect(within(official).getByText("Averages, not quotes")).toBeTruthy();
    expect(official.textContent).toMatch(/Homeowners\$1,420 a year/);
    expect(official.textContent).toMatch(/Renters\$14 a month/);
    expect(official.textContent).toMatch(/Condo\$460 a year/);
    expect(official.textContent).toMatch(/\(2022 data\)/);
    expect(within(official).getByRole("link", { name: /NAIC/ })).toBeTruthy();
    // No 77-row table of identical numbers.
    expect(screen.queryByRole("table", { name: /Average (homeowners|renters) insurance/i })).toBeNull();

    const web = screen.getByRole("heading", { name: "Web estimates for Chicago" }).closest("section")!;
    expect(within(web).getByText("Web (unverified)")).toBeTruthy();
    expect(web.textContent).toMatch(/lower trust/i);

    const table = await screen.findByRole("table", { name: /largest homeowners insurers/i }, { timeout: 3000 });
    expect(within(table).getAllByRole("row").length).toBeGreaterThan(1);
    expect(within(table).getByText("Not stated")).toBeTruthy();
    expect(screen.getByText(/by illinois market share.*not a recommendation/i)).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: "Largest home insurers in Illinois" })).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\bbest\b insurer|cheapest insurer/i);
    expect(document.body.textContent).not.toMatch(BANNED);
    await expectNoAxeViolations();
  });

  it("collapses identical per-area rows into one statewide figure when `official` is missing", () => {
    const base = insuranceAverages();
    const rows = base.averages.map((a) => ({ ...a, homeowners_annual_usd: 1343, renters_monthly_usd: 15, basis: "Illinois average (NAIC, 2022 data)" }));
    expect(officialSummary({ ...base, official: undefined, averages: rows })).toMatchObject({
      homeowners_annual_usd: 1343,
      renters_monthly_usd: 15,
      basis: "Illinois average (NAIC, 2022 data)",
    });
    expect(officialSummary({ ...base, official: undefined })).toBeNull(); // rows differ: no single figure
  });
});
