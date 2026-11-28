import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { LecturerDashboardPage } from "./pages/LecturerDashboardPage";
import { SkillTreePage } from "./pages/SkillTreePage";
import { SlideStudyPage } from "./pages/SlideStudyPage";
import { StudentDashboardPage } from "./pages/StudentDashboardPage";
import { AppProvider } from "./state/AppContext";

export function App() {
  return (
    <AppProvider>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/learn" replace />} />
          <Route path="/learn" element={<StudentDashboardPage />} />
          <Route path="/slides" element={<SlideStudyPage />} />
          <Route path="/slides/:slideId" element={<SlideStudyPage />} />
          <Route path="/tree" element={<SkillTreePage />} />
          <Route path="/lecturer" element={<LecturerDashboardPage />} />
          <Route path="*" element={<Navigate to="/learn" replace />} />
        </Route>
      </Routes>
    </AppProvider>
  );
}

export default App;
