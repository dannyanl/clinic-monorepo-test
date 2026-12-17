import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Modal from "../components/ui/Modal";

describe("Modal accessibility", () => {
  it("exposes a labelled modal dialog", () => {
    render(
      <Modal open title="Edit patient" onClose={() => undefined}>
        <p>Patient details</p>
      </Modal>
    );

    expect(screen.getByRole("dialog", { name: "Edit patient" })).toHaveAttribute("aria-modal", "true");
  });

  it("closes on Escape and restores focus to the trigger", () => {
    const onClose = vi.fn();
    render(
      <>
        <button type="button">Open dialog</button>
        <Modal open title="Confirmation" onClose={onClose}>
          <button type="button">Continue</button>
        </Modal>
      </>
    );

    const trigger = screen.getByRole("button", { name: "Open dialog" });
    trigger.focus();
    fireEvent.keyDown(window, { key: "Escape" });

    expect(onClose).toHaveBeenCalledOnce();
    expect(trigger).toHaveFocus();
  });
});
