import { describe, expect, it } from "vitest";

import type { User } from "../types";
import { canAccess } from "../utils/permissions";

function user(overrides: Partial<User> = {}): User {
  return {
    id: 1,
    email: "a@b.c",
    full_name: "T",
    role: "admin",
    is_active: true,
    created_at: "2026-01-01",
    ...overrides,
  };
}

describe("canAccess", () => {
  it("denies for a null/undefined user", () => {
    expect(canAccess(null, "patients", "read")).toBe(false);
    expect(canAccess(undefined, "patients", "read")).toBe(false);
  });

  it("always lets superadmin pass", () => {
    expect(canAccess(user({ role: "superadmin" }), "patients", "read")).toBe(true);
    expect(canAccess(user({ role: "superadmin" }), "reports", "write")).toBe(true);
  });

  it("authorises by base role when no clinic permissions exist (legacy)", () => {
    expect(canAccess(user({ permissions: null }), "patients", "read")).toBe(true);
    expect(canAccess(user({ permissions: [] }), "reports", "write")).toBe(true);
  });

  it("allows when the resource permission flag is set", () => {
    const u = user({
      permissions: [
        { resource: "patients", can_read: true, can_write: false, can_delete: false, can_export: false },
      ],
    });
    expect(canAccess(u, "patients", "read")).toBe(true);
    expect(canAccess(u, "patients", "write")).toBe(false);
  });

  it("denies when the resource is missing from the permission list", () => {
    const u = user({ permissions: [{ resource: "patients", can_read: true, can_write: true, can_delete: true, can_export: true }] });
    expect(canAccess(u, "inventory", "read")).toBe(false);
  });

  it("maps action to the correct flag", () => {
    const u = user({
      permissions: [{ resource: "reports", can_read: true, can_write: false, can_delete: false, can_export: true }],
    });
    expect(canAccess(u, "reports", "export")).toBe(true);
    expect(canAccess(u, "reports", "delete")).toBe(false);
  });
});