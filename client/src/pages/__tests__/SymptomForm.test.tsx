import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen } from '@testing-library/react';
import SymptomForm from '../SymptomForm';
import { renderWithRouter } from '../../test/render-utils';
import { useStore } from '../../stores/useStore';

vi.mock('../../stores/useStore');

const mockUseStore = vi.mocked(useStore);

beforeEach(() => {
  mockUseStore.mockReturnValue({
    members: [
      { id: 'member-1', name: '张三', relation: '本人', created_at: '', updated_at: '' },
    ],
    fetchMembers: vi.fn(),
    addSymptom: vi.fn().mockResolvedValue({ id: '1' }),
    records: [],
    loadingRecords: false,
    fetchRecords: vi.fn(),
    addRecord: vi.fn(),
    deleteRecord: vi.fn(),
    currentMember: null,
    loadingMembers: false,
    setCurrentMember: vi.fn(),
    addMember: vi.fn(),
    updateMember: vi.fn(),
    deleteMember: vi.fn(),
    symptoms: [],
    loadingSymptoms: false,
    fetchSymptoms: vi.fn(),
    deleteSymptom: vi.fn(),
  } as any);
});

describe('SymptomForm', () => {
  it('renders without crashing', () => {
    renderWithRouter(<SymptomForm />);
    expect(screen.getByText('记录症状')).toBeInTheDocument();
  });

  it('renders all form fields', () => {
    renderWithRouter(<SymptomForm />);
    expect(screen.getByText('成员')).toBeInTheDocument();
    expect(screen.getByText('症状')).toBeInTheDocument();
    expect(screen.getByText('严重程度')).toBeInTheDocument();
    expect(screen.getByText('部位')).toBeInTheDocument();
  });

  it('displays picker placeholder text as string, not object', () => {
    renderWithRouter(<SymptomForm />);
    expect(screen.getByText('请选择成员')).toBeInTheDocument();
    expect(document.body.textContent).not.toContain('[object Object]');
  });
});
