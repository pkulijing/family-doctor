import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import MemberForm from '../MemberForm';
import { renderWithRouter } from '../../test/render-utils';
import { useStore } from '../../stores/useStore';

// Mock the store
vi.mock('../../stores/useStore');

const mockUseStore = vi.mocked(useStore);

beforeEach(() => {
  mockUseStore.mockReturnValue({
    members: [],
    currentMember: null,
    loadingMembers: false,
    fetchMembers: vi.fn(),
    setCurrentMember: vi.fn(),
    addMember: vi.fn().mockResolvedValue({ id: '1', name: 'test' }),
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

describe('MemberForm', () => {
  it('renders without crashing', () => {
    renderWithRouter(<MemberForm />);
    expect(screen.getAllByText('添加成员').length).toBeGreaterThanOrEqual(1);
  });

  it('renders all form fields', () => {
    renderWithRouter(<MemberForm />);
    expect(screen.getByText('姓名')).toBeInTheDocument();
    expect(screen.getByText('关系')).toBeInTheDocument();
    expect(screen.getByText('性别')).toBeInTheDocument();
    expect(screen.getByText('生日')).toBeInTheDocument();
    expect(screen.getByText('血型')).toBeInTheDocument();
    expect(screen.getByText('过敏史')).toBeInTheDocument();
    expect(screen.getByText('慢性病')).toBeInTheDocument();
  });

  it('displays picker placeholder text as string, not object', () => {
    renderWithRouter(<MemberForm />);
    // These should render as plain text, not [object Object]
    expect(screen.getByText('请选择关系')).toBeInTheDocument();
    expect(screen.getByText('请选择性别')).toBeInTheDocument();
    expect(screen.getByText('请选择血型')).toBeInTheDocument();
    expect(screen.getByText('请选择生日')).toBeInTheDocument();

    // Make sure no [object Object] is rendered anywhere
    expect(document.body.textContent).not.toContain('[object Object]');
  });
});
