import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AnswerMarkdown, withCitationLinks } from "@/components/chat/AnswerMarkdown";

const numberOf = (id: string) => ({ c1: 1, c2: 2 })[id as "c1" | "c2"];

describe("AnswerMarkdown", () => {
  it("renders bold, lists and numbered footnotes instead of raw markdown", () => {
    const md = withCitationLinks(
      "**Summary:** Test for radon. [^c1]\n\n- 16.2% of tests were high [^c2]\n- Air quality is Good",
      numberOf,
      false,
    );
    const { container } = render(<AnswerMarkdown text={md} anchorBase="t" />);
    expect(container.textContent).not.toContain("**");
    expect(container.querySelector("strong")?.textContent).toBe("Summary:");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Source 2" }).getAttribute("href")).toBe("#t-cite-2");
  });

  it("drops unknown citations when done and shows pending ones while streaming", () => {
    expect(withCitationLinks("x [^c9]", numberOf, false)).toBe("x ");
    expect(withCitationLinks("x [^c9]", numberOf, true)).toContain("pending");
  });

  it("never renders raw HTML or images from model output", () => {
    const { container } = render(
      <AnswerMarkdown text={'<script>alert(1)</script><b>x</b> ![img](https://e.x/a.png) [ok](javascript:alert(1))'} anchorBase="t" />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });
});
