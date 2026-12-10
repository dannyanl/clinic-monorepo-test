import type { PermissionAction, ResourcePermission, User } from "../types";

const ACTION_TO_FIELD: Record<PermissionAction, keyof ResourcePermission> = {
  read: "can_read",
  write: "can_write",
  delete: "can_delete",
  export: "can_export",
};

/**
 * Granular RBAC check mirroring the backend `require_permission` semantics:
 *  - Superadmin always passes (platform scope).
 *  - Users WITHOUT a tenant-defined clinic role are authorised by base role
 *    alone (legacy behaviour) — no permission list is enforced.
 *  - Users WITH permissions must hold the granular flag for the resource.
 */
export function canAccess(
  user: User | null | undefined,
  resource: string,
  action: PermissionAction = "read"
): boolean {
  if (!user) return false;
  if (user.role === "superadmin") return true;
  const perms = user.permissions;
  if (!perms || perms.length === 0) return true;
  const perm = perms.find((p) => p.resource === resource);
  if (!perm) return false;
  return Boolean(perm[ACTION_TO_FIELD[action]]);
}