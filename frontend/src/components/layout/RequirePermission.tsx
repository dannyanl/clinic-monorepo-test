import { Navigate, Outlet } from "react-router-dom";

import { useAuthStore } from "../../store/authStore";
import { Spinner } from "../ui/Spinner";
import type { PermissionAction, Role } from "../../types";
import { canAccess } from "../../utils/permissions";

interface Props {
  resource: string;
  action?: PermissionAction;
  allow: Role[];
  redirectTo?: string;
}

export default function RequirePermission({
  resource,
  action = "read",
  allow,
  redirectTo = "/dashboard",
}: Props) {
  const { user, accessToken } = useAuthStore((s) => ({
    user: s.user,
    accessToken: s.accessToken,
  }));

  if (accessToken && !user) {
    return (
      <div className="flex items-center justify-center min-h-[50vh]">
        <Spinner />
      </div>
    );
  }

  if (!user) return <Navigate to="/login" replace />;

  if (!allow.includes(user.role as Role)) {
    return <Navigate to={redirectTo} replace />;
  }

  if (!canAccess(user, resource, action)) {
    return <Navigate to={redirectTo} replace />;
  }

  return <Outlet />;
}