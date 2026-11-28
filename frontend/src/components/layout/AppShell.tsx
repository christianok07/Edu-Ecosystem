import {
  BarChart3,
  BookOpen,
  GitBranch,
  GraduationCap,
  LayoutDashboard,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAppContext } from "../../state/AppContext";
import { StatusBanner } from "./StatusBanner";

const NAV_ITEMS = [
  { to: "/learn", label: "Student Dashboard", icon: LayoutDashboard },
  { to: "/slides", label: "Lecture Slides", icon: BookOpen },
  { to: "/tree", label: "Skill Tree", icon: GitBranch },
  { to: "/lecturer", label: "Lecturer Dashboard", icon: BarChart3 },
] as const;

export function AppShell() {
  const {
    health,
    users,
    selectedUserId,
    selectedUser,
    studentProgress,
    isBootLoading,
    isProgressLoading,
    error,
    selectUser,
    refreshSession,
    clearError,
  } = useAppContext();

  const navigate = useNavigate();
  const location = useLocation();

  const handlePersonaChange = (nextUserId: string) => {
    selectUser(nextUserId);
    const nextUser = users.find((u) => u.id === nextUserId);
    if (!nextUser) return;

    if (nextUser.role === "lecturer" && location.pathname !== "/lecturer") {
      navigate("/lecturer");
    } else if (
      nextUser.role === "student" &&
      location.pathname === "/lecturer"
    ) {
      navigate("/learn");
    }
  };

  const isBackendHealthy = health?.status === "ok";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <GraduationCap className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold tracking-tight text-slate-900">
                  Edu-Ecosystem
                </span>
                <span className="hidden rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 sm:inline-flex">
                  Probability &amp; Statistics
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Prerequisite-aware adaptive learning platform
              </p>
            </div>
          </div>

          {/* Right controls: Health, XP, Persona Switcher */}
          <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
            {/* Backend Connectivity Pill */}
            <div
              title={
                isBackendHealthy
                  ? `Connected (${health.llm_provider})`
                  : "Backend disconnected"
              }
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                isBootLoading
                  ? "border-slate-200 bg-slate-100 text-slate-600"
                  : isBackendHealthy
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-rose-200 bg-rose-50 text-rose-700"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  isBootLoading
                    ? "bg-slate-400 animate-pulse"
                    : isBackendHealthy
                    ? "bg-emerald-500"
                    : "bg-rose-500"
                }`}
              />
              <span>
                {isBootLoading
                  ? "Connecting..."
                  : isBackendHealthy
                  ? `API Ready · ${health.llm_provider}`
                  : "API Offline"}
              </span>
            </div>

            {/* XP Pill (student only) or Lecturer mode badge */}
            {selectedUser?.role === "student" ? (
              <div
                aria-label="Selected student XP"
                className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 tabular-nums"
              >
                <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
                {isProgressLoading || !studentProgress ? (
                  <span>Loading XP...</span>
                ) : (
                  <span>{studentProgress.total_xp} XP</span>
                )}
              </div>
            ) : selectedUser?.role === "lecturer" ? (
              <div className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                <UserCheck className="h-3.5 w-3.5 text-slate-600" />
                <span>Lecturer Mode</span>
              </div>
            ) : null}

            {/* Persona Switcher */}
            <label className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs">
              <span className="font-medium text-slate-500">Persona</span>
              <select
                aria-label="Select demo persona"
                disabled={isBootLoading || users.length === 0}
                value={selectedUserId ?? ""}
                onChange={(e) => handlePersonaChange(e.target.value)}
                className="bg-transparent font-medium text-slate-900 focus:outline-none disabled:opacity-50"
              >
                {users.length === 0 ? (
                  <option value="">No users loaded</option>
                ) : (
                  users.map((user) => (
                    <option key={user.id} value={user.id}>
                      {user.name} ({user.role})
                    </option>
                  ))
                )}
              </select>
            </label>
          </div>
        </div>

        {/* Route Navigation */}
        <nav
          aria-label="Primary navigation"
          className="mx-auto flex max-w-7xl items-center gap-1 overflow-x-auto px-4 pb-2 sm:px-6"
        >
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        {error && (
          <div className="mb-5">
            <StatusBanner
              message={error}
              onRetry={() => void refreshSession()}
              onDismiss={clearError}
            />
          </div>
        )}
        <Outlet />
      </main>
    </div>
  );
}
