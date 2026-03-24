import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  List,
  Tag,
  Button,
  Empty,
  Tabs,
  SwipeAction,
  Dialog,
  Toast,
  SpinLoading,
} from 'antd-mobile';
import { AddOutline } from 'antd-mobile-icons';
import { useStore } from '../stores/useStore';
import { RECORD_TYPE_LABELS, type RecordType } from '../types';
import dayjs from 'dayjs';

const TABS: { key: string; title: string }[] = [
  { key: 'all', title: '全部' },
  { key: 'prescription', title: '处方' },
  { key: 'examination', title: '检查' },
  { key: 'diagnosis', title: '诊断' },
  { key: 'report', title: '体检' },
];

export default function RecordList() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const memberId = searchParams.get('member_id');

  const { records, loadingRecords, fetchRecords, deleteRecord } = useStore();
  const [activeTab, setActiveTab] = useState('all');

  useEffect(() => {
    fetchRecords({ member_id: memberId || undefined });
  }, [memberId]);

  const filteredRecords = activeTab === 'all'
    ? records
    : records.filter((r) => r.type === activeTab);

  const handleDelete = async (id: string) => {
    const result = await Dialog.confirm({
      content: '确定要删除这条记录吗？',
    });
    if (result) {
      try {
        await deleteRecord(id);
        Toast.show({ content: '删除成功' });
      } catch (e) {
        Toast.show({ content: '删除失败' });
      }
    }
  };

  return (
    <div className="page">
      <header className="page-header">
        <h1>医疗记录</h1>
        <Button color="primary" fill="none" onClick={() => navigate('/records/add')}>
          <AddOutline /> 添加
        </Button>
      </header>

      <Tabs activeKey={activeTab} onChange={setActiveTab}>
        {TABS.map((tab) => (
          <Tabs.Tab key={tab.key} title={tab.title} />
        ))}
      </Tabs>

      {loadingRecords ? (
        <div className="loading-container">
          <SpinLoading color="primary" />
        </div>
      ) : filteredRecords.length === 0 ? (
        <Empty description="暂无记录" style={{ padding: '64px 0' }}>
          <Button color="primary" onClick={() => navigate('/records/add')}>
            添加第一条记录
          </Button>
        </Empty>
      ) : (
        <List>
          {filteredRecords.map((record) => (
            <SwipeAction
              key={record.id}
              rightActions={[
                {
                  key: 'delete',
                  text: '删除',
                  color: 'danger',
                  onClick: () => handleDelete(record.id),
                },
              ]}
            >
              <List.Item
                description={
                  <>
                    <span>{record.member_name}</span>
                    {record.hospital && <span> · {record.hospital}</span>}
                    {record.visit_date && (
                      <span> · {dayjs(record.visit_date).format('YYYY-MM-DD')}</span>
                    )}
                  </>
                }
                onClick={() => navigate(`/records/${record.id}`)}
                arrow
                extra={
                  <Tag color="primary" fill="outline">
                    {RECORD_TYPE_LABELS[record.type]}
                  </Tag>
                }
              >
                {record.title || RECORD_TYPE_LABELS[record.type]}
              </List.Item>
            </SwipeAction>
          ))}
        </List>
      )}
    </div>
  );
}
