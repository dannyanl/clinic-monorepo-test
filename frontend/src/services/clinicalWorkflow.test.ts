import { beforeEach, describe, expect, it, vi } from "vitest";

const { get, post } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}));

vi.mock("./api", () => ({
  default: { get, post },
}));

import { createAppointmentInvoice, listClinicServices } from "./clinicalWorkflow";

describe("clinical workflow billing client", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
  });

  it("loads the active service catalog from the clinic API", async () => {
    const catalog = [{ id: 7, name: "Consultation", price: "45.00", currency: "USD" }];
    get.mockResolvedValue({ data: catalog });

    await expect(listClinicServices()).resolves.toEqual(catalog);
    expect(get).toHaveBeenCalledWith("/clinic-services");
  });

  it("creates an invoice against the selected completed appointment using service IDs", async () => {
    const invoice = { id: 12, appointment_id: 5, patient_id: 9, total: "49.50" };
    post.mockResolvedValue({ data: invoice });

    await expect(createAppointmentInvoice(5, {
      service_ids: [7],
      tax_rate: "10.00",
      discount_total: "0.00",
    })).resolves.toEqual(invoice);

    expect(post).toHaveBeenCalledWith("/clinic-invoices/from-appointment/5", {
      service_ids: [7],
      tax_rate: "10.00",
      discount_total: "0.00",
    });
  });
});
