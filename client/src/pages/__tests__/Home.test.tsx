import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen } from '@testing-library/react';
import Home from '../Home';
import { renderWithRouter } from '../../test/render-utils';
import { useStore } from '../../stores/useStore';

vi.mock('../../stores/useStore');

const mockUseStore = vi.mocked(useStore);

beforeEach(() => {
  mockUseStore.mockReturnValue({
    members: [],
    currentMember: null,
    loadingMembers: false,
    fetchMembers: vi.fn(),
    setCurrentMember: vi.fn(),
    addMember: vi.fn(),
    updateMember: vi.fn(),
    deleteMember: vi.fn(),
    records: [],
    loadingRecords: false,
    fetchRecords: vi.fn(),
    addRecord: vi.fn(),
    deleteRecord: vi.fn(),
    symptoms: [],
    loadingSymptoms: false,
    fetchSymptoms: vi.fn(),
    addSymptom: vi.fn(),
    deleteSymptom: vi.fn(),
  } as any);
});

describe('Home', () => {
  it('renders home page title', () => {
    renderWithRouter(<Home />);
    expect(screen.getByText('家庭医生')).toBeInTheDocument();
  });

  it('shows empty states when no data', () => {
    renderWithRouter(<Home />);
    expect(screen.getByText('还没有添加家庭成员')).toBeInTheDocument();
    expect(screen.getByText('暂无医疗记录')).toBeInTheDocument();
  });

  it('renders quick action buttons', () => {
    renderWithRouter(<Home />);
    expect(screen.getByText('添加医疗记录')).toBeInTheDocument();
    expect(screen.getByText('记录不适症状')).toBeInTheDocument();
  });

  it('shows members when data exists', () => {
    mockUseStore.mockReturnValue({
      members: [
        { id: '1', name: '张三', relation: '本人', gender: 'male', created_at: '', updated_at: '' },
        { id: '2', name: '李四', relation: '配偶', gender: 'female', created_at: '', updated_at: '' },
      ],
      loadingMembers: false,
      fetchMembers: vi.fn(),
      records: [],
      fetchRecords: vi.fn(),
      // rest of store
      currentMember: null,
      setCurrentMember: vi.fn(),
      addMember: vi.fn(),
      updateMember: vi.fn(),
      deleteMember: vi.fn(),
      loadingRecords: false,
      addRecord: vi.fn(),
      deleteRecord: vi.fn(),
      symptoms: [],
      loadingSymptoms: false,
      fetchSymptoms: vi.fn(),
      addSymptom: vi.fn(),
      deleteSymptom: vi.fn(),
    } as any);

    renderWithRouter(<Home />);
    expect(screen.getByText('张三')).toBeInTheDocument();
    expect(screen.getByText('李四')).toBeInTheDocument();
  });
});
