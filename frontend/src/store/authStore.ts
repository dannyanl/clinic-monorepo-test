import { create } from "zustand";
import { persist } from "zustand/middleware";

import type { User } from "../types";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  activeTenantSlug: string | null;
  _hasHydrated: boolean;
  setTokens: (a: string, r: string) => void;
  setUser: (u: User | null) => void;
  setActiveTenantSlug: (slug: string | null) => void;
  logout: () => void;
  isAuthenticated: () => boolean;
  setHasHydrated: (v: boolean) => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      activeTenantSlug: null,
      _hasHydrated: false,
      setTokens: (a, r) => set({ accessToken: a, refreshToken: r }),
      setUser: (u) => set({ user: u }),
      setActiveTenantSlug: (slug) => set({ activeTenantSlug: slug }),
      logout: () => set({ accessToken: null, refreshToken: null, user: null, activeTenantSlug: null }),
      isAuthenticated: () => !!get().accessToken,
      setHasHydrated: (v) => set({ _hasHydrated: v }),
    }),
    {
      name: "clinic-auth",
      onRehydrateStorage: () => (state) => {
        state?.setHasHydrated(true);
      },
    }
  )
);
