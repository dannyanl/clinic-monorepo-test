import { Navigate, Outlet, useLocation } from "react-router-dom";

import { useAuthStore } from "../../store/authStore";
import { Spinner } from "../ui/Spinner";

export default function RequireAuth() {
  const { accessToken, _hasHydrated } = useAuthStore((s) => ({
    accessToken: s.accessToken,
    _hasHydrated: s._hasHydrated,
  }));
  const location = useLocation();

  if (!_hasHydrated) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <Spinner />
      </div>
    );
  }

  if (!accessToken) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}
