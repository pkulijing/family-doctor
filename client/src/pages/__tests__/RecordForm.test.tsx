import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen } from '@testing-library/react';
import RecordForm from '../RecordForm';
import { renderWithRouter } from '../../test/render-utils';
import { useStore } from '../../stores/useStore';

vi.mock('../../stores/useStore');

const mockUseStore = vi.mocked(useStore);

beforeEach(() => {
  mockUseStore.mockReturnValue({
    members: [
      { id: 'member-1', name: '张三', relation: '本人', created_at: '', updated_at: '' },
      { id: 'member-2', name: '李四', relation: '配偶', created_at: '', updated_at: '' },
    ],
    fetchMembers: vi.fn(),
    addRecord: vi.fn().mockResolvedValue({ id: '1' }),
    records: [],
    loadingRecords: false,
    fetchRecords: vi.fn(),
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
    addSymptom: vi.fn(),
    deleteSymptom: vi.fn(),
  } as any);
});

describe('RecordForm', () => {
  it('renders without crashing', () => {
    renderWithRouter(<RecordForm />);
    expect(screen.getByText('添加医疗记录')).toBeInTheDocument();
  });

  it('renders all form fields', () => {
    renderWithRouter(<RecordForm />);
    expect(screen.getByText('成员')).toBeInTheDocument();
    expect(screen.getByText('类型')).toBeInTheDocument();
    expect(screen.getByText('标题')).toBeInTheDocument();
    expect(screen.getByText('日期')).toBeInTheDocument();
    expect(screen.getByText('医院')).toBeInTheDocument();
    expect(screen.getByText('科室')).toBeInTheDocument();
    expect(screen.getByText('医生')).toBeInTheDocument();
  });

  it('displays picker placeholder text as string, not object', () => {
    renderWithRouter(<RecordForm />);
    expect(screen.getByText('请选择成员')).toBeInTheDocument();
    expect(screen.getByText('请选择类型')).toBeInTheDocument();
    expect(screen.getByText('请选择日期')).toBeInTheDocument();
    expect(document.body.textContent).not.toContain('[object Object]');
  });
});
