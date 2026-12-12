import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import ChecklistPage from "@/app/checklist/page";
import { expectNoAxeViolations, renderPage } from "./helpers";

type Handler = ((e: unknown) => void) | null;

class FakeRecognition {
  static last: FakeRecognition | null = null;
  lang = "";
  continuous = false;
  interimResults = false;
  onresult: Handler = null;
  onend: (() => void) | null = null;
  onerror: Handler = null;
  started = false;
  constructor() {
    FakeRecognition.last = this;
  }
  start() {
    this.started = true;
  }
  stop() {
    this.started = false;
    this.onend?.();
  }
  abort() {
    this.started = false;
  }
  say(text: string, isFinal = true) {
    this.onresult?.({ resultIndex: 0, results: [{ isFinal, 0: { transcript: text } }] });
  }
}

const speak = vi.fn();
const cancel = vi.fn();

function installVoice() {
  (window as unknown as { webkitSpeechRecognition: unknown }).webkitSpeechRecognition = FakeRecognition;
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = { speak, cancel };
  (window as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = class {
    text: string;
    lang = "";
    onend: (() => void) | null = null;
    onerror: (() => void) | null = null;
    constructor(t: string) {
      this.text = t;
    }
  };
}

function removeVoice() {
  const w = window as unknown as Record<string, unknown>;
  delete w.webkitSpeechRecognition;
  delete w.SpeechRecognition;
  delete w.speechSynthesis;
  delete w.SpeechSynthesisUtterance;
}

async function openChatDialog() {
  const user = userEvent.setup();
  (globalThis as unknown as { __pathname: string }).__pathname = "/checklist";
  renderPage(<ChecklistPage />);
  await user.click(screen.getByRole("button", { name: /let's chat/i }));
  const dialog = await screen.findByRole("dialog", { name: /let's chat/i });
  return { user, dialog };
}

afterEach(() => {
  removeVoice();
  speak.mockClear();
  cancel.mockClear();
});

describe("Voice controls in Let's chat", () => {
  it("are hidden when the browser has no Web Speech API", async () => {
    removeVoice();
    const { dialog } = await openChatDialog();
    expect(within(dialog).queryByRole("button", { name: /speak/i })).toBeNull();
    expect(within(dialog).queryByRole("button", { name: /read answers aloud/i })).toBeNull();
    await expectNoAxeViolations();
  });

  it("mic is a keyboard-operable toggle with a visible + announced listening indicator, and fills the question", async () => {
    installVoice();
    const { user, dialog } = await openChatDialog();
    const mic = within(dialog).getByRole("button", { name: /speak/i });
    expect(mic.getAttribute("aria-pressed")).toBe("false");
    expect(within(dialog).queryByTestId("mic-indicator")).toBeNull();

    mic.focus();
    await user.keyboard("{Enter}");
    expect(mic.getAttribute("aria-pressed")).toBe("true");
    expect(FakeRecognition.last?.started).toBe(true);
    expect(within(dialog).getByTestId("mic-indicator").textContent).toMatch(/microphone on/i);
    expect(within(dialog).getAllByRole("status").some((s) => /microphone on/i.test(s.textContent ?? ""))).toBe(true);
    await expectNoAxeViolations(); // with the mic active

    act(() => FakeRecognition.last!.say("Is radon a problem in Portage Park?"));
    expect((within(dialog).getByLabelText("Your question") as HTMLTextAreaElement).value).toBe("Is radon a problem in Portage Park?");

    // Toggling off closes the microphone.
    await user.click(mic);
    expect(mic.getAttribute("aria-pressed")).toBe("false");
    expect(FakeRecognition.last?.started).toBe(false);
    expect(within(dialog).queryByTestId("mic-indicator")).toBeNull();
  });

  it("reads finished answers aloud when switched on", async () => {
    installVoice();
    const { user, dialog } = await openChatDialog();
    const readAloud = within(dialog).getByRole("button", { name: /read answers aloud/i });
    await user.click(readAloud);
    expect(readAloud.getAttribute("aria-pressed")).toBe("true");
    await user.type(within(dialog).getByLabelText("Your question"), "Do I need sewer backup coverage?{Enter}");
    await within(dialog).findByRole("button", { name: "Helpful" }, { timeout: 5000 });
    expect(speak).toHaveBeenCalledTimes(1);
    const utterance = speak.mock.calls[0][0] as { text: string };
    expect(utterance.text).toMatch(/^Your next step:/);
    expect(utterance.text).not.toMatch(/\[\^/);
    await expectNoAxeViolations();
  });
});
