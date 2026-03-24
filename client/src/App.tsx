import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { SafeArea } from 'antd-mobile';
import Layout from './components/Layout';
import Home from './pages/Home';
import MemberList from './pages/MemberList';
import MemberForm from './pages/MemberForm';
import MemberDetail from './pages/MemberDetail';
import RecordList from './pages/RecordList';
import RecordForm from './pages/RecordForm';
import RecordDetail from './pages/RecordDetail';
import SymptomForm from './pages/SymptomForm';
import './App.css';

function App() {
  return (
    <BrowserRouter>
      <SafeArea position="top" />
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="members" element={<MemberList />} />
          <Route path="members/add" element={<MemberForm />} />
          <Route path="members/:id" element={<MemberDetail />} />
          <Route path="members/:id/edit" element={<MemberForm />} />
          <Route path="records" element={<RecordList />} />
          <Route path="records/add" element={<RecordForm />} />
          <Route path="records/:id" element={<RecordDetail />} />
          <Route path="symptoms/add" element={<SymptomForm />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
      <SafeArea position="bottom" />
    </BrowserRouter>
  );
}

export default App;
