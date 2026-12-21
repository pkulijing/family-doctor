import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/AppShell";
import { ThemeProvider } from "@/components/theme-provider";
import { BatchImportPage } from "@/pages/BatchImportPage";
import { HomePage } from "@/pages/HomePage";
import { IndicatorsPage } from "@/pages/IndicatorsPage";
import { MemberDetailPage } from "@/pages/MemberDetailPage";
import { MemberFormPage } from "@/pages/MemberFormPage";
import { MembersPage } from "@/pages/MembersPage";
import { RecordDetailPage } from "@/pages/RecordDetailPage";
import { RecordFormPage } from "@/pages/RecordFormPage";
import { RecordsPage } from "@/pages/RecordsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { SymptomFormPage } from "@/pages/SymptomFormPage";

export function App() {
  return (
    <ThemeProvider defaultTheme="dark">
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<AppShell />}>
            <Route index element={<HomePage />} />
            <Route path="members" element={<MembersPage />} />
            <Route path="members/add" element={<MemberFormPage />} />
            <Route path="members/:id" element={<MemberDetailPage />} />
            <Route path="members/:id/edit" element={<MemberFormPage />} />
            <Route path="records" element={<RecordsPage />} />
            <Route path="records/batch" element={<BatchImportPage />} />
            <Route path="records/batch/:batchId" element={<BatchImportPage />} />
            <Route path="records/add" element={<RecordFormPage />} />
            <Route path="records/:id" element={<RecordDetailPage />} />
            <Route path="records/:id/edit" element={<RecordFormPage />} />
            <Route path="indicators" element={<IndicatorsPage />} />
            <Route path="symptoms/add" element={<SymptomFormPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  );
}

export default App;
