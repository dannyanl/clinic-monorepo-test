import { Navigate, Outlet } from "react-router-dom";

import { useAuthStore } from "../../store/authStore";
import { Spinner } from "../ui/Spinner";
import type { Role } from "../../types";

interface Props {
  allow: Role[];
  redirectTo?: string;
}

export default function RequireRole({ allow, redirectTo = "/dashboard" }: Props) {
  const { user, accessToken } = useAuthStore((s) => ({
    user: s.user,
    accessToken: s.accessToken,
  }));

  // Token present but user profile not yet loaded (async getMe() in flight)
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

  return <Outlet />;
}
