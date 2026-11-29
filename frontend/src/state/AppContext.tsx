import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { apiClient, ApiError } from "../api/client";
import type {
  HealthResponse,
  ConceptGraphResponse,
  MentorPreferencesRequest,
  MentorPreferencesResponse,
  StudentProgressResponse,
  User,
} from "../types/api";

interface AppContextValue {
  health: HealthResponse | null;
  users: User[];
  selectedUserId: string | null;
  selectedUser: User | null;
  studentProgress: StudentProgressResponse | null;
  conceptGraph: ConceptGraphResponse | null;
  isBootLoading: boolean;
  isProgressLoading: boolean;
  error: string | null;
  selectUser: (userId: string) => void;
  refreshSession: () => Promise<void>;
  refreshStudentProgress: () => Promise<void>;
  updateMentorPreferences: (
    userId: string,
    preferences: MentorPreferencesRequest
  ) => Promise<MentorPreferencesResponse>;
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
  const [conceptGraph, setConceptGraph] =
    useState<ConceptGraphResponse | null>(null);
  const [isBootLoading, setIsBootLoading] = useState<boolean>(true);
  const [isProgressLoading, setIsProgressLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const studentRequestId = useRef(0);
  const selectedStudentId = useRef<string | null>(null);

  const selectedUser = useMemo(
    () => users.find((u) => u.id === selectedUserId) ?? null,
    [users, selectedUserId]
  );
  selectedStudentId.current = selectedUser?.role === "student" ? selectedUser.id : null;

  const fetchStudentDataForUser = useCallback(async (studentId: string | null) => {
    const requestId = ++studentRequestId.current;
    if (!studentId) {
      // Lecturer personas are not students; never call student-only endpoints with a lecturer ID.
      setStudentProgress(null);
      setConceptGraph(null);
      setIsProgressLoading(false);
      return;
    }

    setIsProgressLoading(true);
    try {
      const [progress, graph] = await Promise.all([
        apiClient.getStudentProgress(studentId),
        apiClient.getConceptGraph(studentId),
      ]);
      if (requestId !== studentRequestId.current) return;
      setStudentProgress(progress);
      setConceptGraph(graph);
    } catch (err) {
      if (requestId !== studentRequestId.current) return;
      setStudentProgress(null);
      setConceptGraph(null);
      setError(formatError(err));
    } finally {
      if (requestId === studentRequestId.current) {
        setIsProgressLoading(false);
      }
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
    void fetchStudentDataForUser(
      selectedUser?.role === "student" ? selectedUser.id : null
    );
  }, [selectedUser?.id, selectedUser?.role, fetchStudentDataForUser]);

  const selectUser = useCallback((userId: string) => {
    setError(null);
    setSelectedUserId(userId);
  }, []);

  const refreshStudentProgress = useCallback(async () => {
    await fetchStudentDataForUser(selectedStudentId.current);
  }, [fetchStudentDataForUser]);

  const updateMentorPreferences = useCallback(
    async (userId: string, preferences: MentorPreferencesRequest) => {
      const response = await apiClient.updateMentorPreferences(userId, preferences);
      setUsers((currentUsers) =>
        currentUsers.map((user) =>
          user.id === response.user_id
            ? {
                ...user,
                mentor_opt_in: response.mentor_opt_in,
                is_available: response.is_available,
              }
            : user
        )
      );
      return response;
    },
    []
  );

  const clearError = useCallback(() => setError(null), []);

  const value = useMemo<AppContextValue>(
    () => ({
      health,
      users,
      selectedUserId,
      selectedUser,
      studentProgress,
      conceptGraph,
      isBootLoading,
      isProgressLoading,
      error,
      selectUser,
      refreshSession,
      refreshStudentProgress,
      updateMentorPreferences,
      clearError,
    }),
    [
      health,
      users,
      selectedUserId,
      selectedUser,
      studentProgress,
      conceptGraph,
      isBootLoading,
      isProgressLoading,
      error,
      selectUser,
      refreshSession,
      refreshStudentProgress,
      updateMentorPreferences,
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
