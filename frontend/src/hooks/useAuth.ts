import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

import {
  getMe, login as apiLogin, register as apiRegister,
  registerPatient as apiRegisterPatient,
  registerAdmin as apiRegisterAdmin,
  registerStaff as apiRegisterStaff,
} from "../services/auth";
import { useAuthStore } from "../store/authStore";
import { getClinicOnboarding } from "../services/tenants";

export function useAuth() {
  const { accessToken, user, setTokens, setUser, logout } = useAuthStore();
  const navigate = useNavigate();

  useEffect(() => {
    if (accessToken && !user) {
      getMe().then(setUser).catch(() => logout());
    }
  }, [accessToken, user, setUser, logout]);

  async function signIn(email: string, password: string) {
    const tokens = await apiLogin(email, password);
    setTokens(tokens.access_token, tokens.refresh_token);
    const me = await getMe();
    setUser(me);
    if (me.role === "admin") {
      try {
        const onboarding = await getClinicOnboarding();
        navigate(onboarding.onboarding_completed ? "/dashboard" : "/onboarding");
      } catch {
        navigate("/dashboard");
      }
    } else {
      navigate("/dashboard");
    }
  }

  async function signUp(payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    dni?: string;
    birth_date?: string;
    role?: string;
  }) {
    const tokens = await apiRegister(payload);
    setTokens(tokens.access_token, tokens.refresh_token);
    const me = await getMe();
    setUser(me);
    navigate("/dashboard");
  }

  async function registerPatient(payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    tenant_id?: number;
    dni?: string;
    country_code?: string;
    identity_country_code?: string;
    birth_date?: string;
  }) {
    const tokens = await apiRegisterPatient(payload);
    setTokens(tokens.access_token, tokens.refresh_token);
    const me = await getMe();
    setUser(me);
    navigate("/dashboard");
  }

  async function registerAdmin(payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    clinic_name: string;
    clinic_address?: string;
    clinic_city?: string;
    clinic_country?: string;
    clinic_phone?: string;
    clinic_lat?: number;
    clinic_lng?: number;
    timezone?: string;
    default_currency?: string;
    default_lang?: string;
  }) {
    return apiRegisterAdmin(payload);
  }

  async function registerStaff(payload: {
    email: string;
    password: string;
    full_name: string;
    phone?: string;
    role: string;
    clinic_role_id?: number;
  }) {
    const tokens = await apiRegisterStaff(payload);
    setTokens(tokens.access_token, tokens.refresh_token);
    const me = await getMe();
    setUser(me);
    navigate("/dashboard");
  }

  function signOut() {
    logout();
    navigate("/login");
  }

  return {
    user, signIn, signUp, signOut, isAuthenticated: !!accessToken,
    registerPatient, registerAdmin, registerStaff,
  };
}
