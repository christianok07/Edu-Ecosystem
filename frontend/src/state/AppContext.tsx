import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { apiClient, ApiError } from "../api/client";
import type {
  HealthResponse,
  StudentProgressResponse,
  User,
} from "../types/api";

interface AppContextValue {
  health: HealthResponse | null;
  users: User[];
  selectedUserId: string | null;
  selectedUser: User | null;
  studentProgress: StudentProgressResponse | null;
  isBootLoading: boolean;
  isProgressLoading: boolean;
  error: string | null;
  selectUser: (userId: string) => void;
  refreshSession: () => Promise<void>;
  refreshStudentProgress: () => Promise<void>;
  clearError: () => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

function formatError(err: unknown): string {
  if (err instanceof ApiError) {
    return err.detail;
  }
  if (err instanceof Error) {
    return err.message;
  }
  return "An unexpected error occurred";
}

function pickDefaultUserId(users: User[]): string | null {
  const alex = users.find((u) => u.id === "alex" && u.role === "student");
  if (alex) return alex.id;
  const firstStudent = users.find((u) => u.role === "student");
  return firstStudent?.id ?? users[0]?.id ?? null;
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);
  const [studentProgress, setStudentProgress] =
    useState<StudentProgressResponse | null>(null);
  const [isBootLoading, setIsBootLoading] = useState<boolean>(true);
  const [isProgressLoading, setIsProgressLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const selectedUser = useMemo(
    () => users.find((u) => u.id === selectedUserId) ?? null,
    [users, selectedUserId]
  );

  const fetchProgressForUser = useCallback(async (user: User | null) => {
    // Lecturer personas are not students; never call student-only endpoints with a lecturer ID.
    if (!user || user.role !== "student") {
      setStudentProgress(null);
      setIsProgressLoading(false);
      return;
    }

    setIsProgressLoading(true);
    try {
      const progress = await apiClient.getStudentProgress(user.id);
      setStudentProgress(progress);
    } catch (err) {
      setStudentProgress(null);
      setError(formatError(err));
    } finally {
      setIsProgressLoading(false);
    }
  }, []);

  const refreshSession = useCallback(async () => {
    setIsBootLoading(true);
    setError(null);
    try {
      const [healthData, usersData] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getUsers(),
      ]);
      setHealth(healthData);
      setUsers(usersData);
      setSelectedUserId((prev) => {
        if (prev && usersData.some((u) => u.id === prev)) {
          return prev;
        }
        return pickDefaultUserId(usersData);
      });
    } catch (err) {
      setHealth(null);
      setError(formatError(err));
    } finally {
      setIsBootLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  useEffect(() => {
    void fetchProgressForUser(selectedUser);
  }, [selectedUser, fetchProgressForUser]);

  const selectUser = useCallback((userId: string) => {
    setError(null);
    setSelectedUserId(userId);
  }, []);

  const refreshStudentProgress = useCallback(async () => {
    await fetchProgressForUser(selectedUser);
  }, [fetchProgressForUser, selectedUser]);

  const clearError = useCallback(() => setError(null), []);

  const value = useMemo<AppContextValue>(
    () => ({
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
      refreshStudentProgress,
      clearError,
    }),
    [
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
      refreshStudentProgress,
      clearError,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useAppContext must be used within an AppProvider");
  }
  return ctx;
}
