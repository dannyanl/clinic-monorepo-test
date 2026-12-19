import { useState } from "react";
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
    function Harness() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>Open dialog</button>
          <Modal open={open} title="Confirmation" onClose={() => { onClose(); setOpen(false); }}>
            <button type="button">Continue</button>
          </Modal>
        </>
      );
    }

    render(<Harness />);
    const trigger = screen.getByRole("button", { name: "Open dialog" });
    trigger.focus();
    fireEvent.click(trigger);
    expect(screen.getByRole("dialog", { name: "Confirmation" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });

    expect(onClose).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
});
