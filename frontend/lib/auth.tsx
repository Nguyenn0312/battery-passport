"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";
import type { Role, User } from "./types";

interface AuthState {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => void;
}

const Ctx = createContext<AuthState>({ user: null, ready: false, login: async () => { throw new Error("no auth"); }, logout: () => {} });

export const HOME: Record<Role, string> = { owner: "/owner", garage: "/garage", client: "/client", sorting: "/sorting" };

const AREAS: [string, Role][] = [["/owner", "owner"], ["/garage", "garage"], ["/client", "client"], ["/sorting", "sorting"]];

/** Which role a path belongs to (null for shared pages: /p/..., /scan, /notifications). */
export function areaRole(path: string): Role | null {
  const hit = AREAS.find(([p]) => path === p || path.startsWith(`${p}/`) || path.startsWith(`${p}?`));
  return hit ? hit[1] : null;
}

/**
 * Where to go after login: back to `next` only when it is a local page this role may open
 * (a passport page, scan, notifications or its own area); otherwise the role's home.
 * Rejects absolute and protocol-relative URLs, so `next` cannot redirect off the site.
 */
export function landingFor(role: Role, next?: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return HOME[role];
  if (next === "/" || next.startsWith("/login")) return HOME[role];
  const owner = areaRole(next);
  if (owner && owner !== role) return HOME[role];
  return next;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem("bp.user");
      if (raw && window.localStorage.getItem("bp.token")) setUser(JSON.parse(raw));
    } catch {
      /* storage unavailable */
    }
    setReady(true);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api<{ token: string; user: User }>("/auth/login", { method: "POST", json: { email, password } });
    try {
      window.localStorage.setItem("bp.token", res.token);
      window.localStorage.setItem("bp.user", JSON.stringify(res.user));
    } catch {
      /* storage unavailable */
    }
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(() => {
    try {
      window.localStorage.removeItem("bp.token");
      window.localStorage.removeItem("bp.user");
    } catch {
      /* ignore */
    }
    setUser(null);
  }, []);

  return <Ctx.Provider value={{ user, ready, login, logout }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);
