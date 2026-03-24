import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  NavBar,
  Avatar,
  Card,
  List,
  Tag,
  Tabs,
  Empty,
  Button,
  SpinLoading,
} from 'antd-mobile';
import { EditSOutline, AddOutline } from 'antd-mobile-icons';
import { useStore } from '../stores/useStore';
import { memberApi } from '../api';
import type { MedicalRecord, SymptomLog } from '../types';
import { RECORD_TYPE_LABELS } from '../types';
import dayjs from 'dayjs';

export default function MemberDetail() {
  const navigate = useNavigate();
  const { id } = useParams();
  const { members, fetchMembers } = useStore();

  const [records, setRecords] = useState<MedicalRecord[]>([]);
  const [symptoms, setSymptoms] = useState<SymptomLog[]>([]);
  const [loading, setLoading] = useState(true);

  const member = members.find((m) => m.id === id);

  useEffect(() => {
    if (!member) {
      fetchMembers();
    }
    loadData();
  }, [id]);

  const loadData = async () => {
    if (!id) return;
    setLoading(true);
    try {
      const [recordsRes, symptomsRes] = await Promise.all([
        memberApi.getRecords(id),
        memberApi.getSymptoms(id),
      ]);
      setRecords(recordsRes.data.data);
      setSymptoms(symptomsRes.data.data);
    } finally {
      setLoading(false);
    }
  };

  if (!member) {
    return (
      <div className="loading-container">
        <SpinLoading color="primary" />
      </div>
    );
  }

  return (
    <div className="page member-detail-page">
      <NavBar
        onBack={() => navigate(-1)}
        right={
          <EditSOutline
            style={{ fontSize: 20 }}
            onClick={() => navigate(`/members/${id}/edit`)}
          />
        }
      >
        {member.name}
      </NavBar>

      <Card className="member-profile">
        <div className="profile-header">
          <Avatar
            style={{
              '--size': '64px',
              '--border-radius': '50%',
              backgroundColor: member.gender === 'female' ? '#ff6b9d' : '#4a90d9',
            }}
          >
            {member.name[0]}
          </Avatar>
          <div className="profile-info">
            <h2>{member.name}</h2>
            <div className="tags">
              {member.relation && <Tag color="primary">{member.relation}</Tag>}
              {member.blood_type && <Tag color="default">{member.blood_type}</Tag>}
              {member.gender && (
                <Tag color={member.gender === 'female' ? 'danger' : 'primary'}>
                  {member.gender === 'female' ? '女' : '男'}
                </Tag>
              )}
            </div>
          </div>
        </div>

        {(member.allergies || member.chronic_diseases) && (
          <div className="health-info">
            {member.allergies && (
              <div className="info-item">
                <span className="label">过敏史:</span>
                <span className="value">{member.allergies}</span>
              </div>
            )}
            {member.chronic_diseases && (
              <div className="info-item">
                <span className="label">慢性病:</span>
                <span className="value">{member.chronic_diseases}</span>
              </div>
            )}
          </div>
        )}
      </Card>

      <div className="quick-add">
        <Button
          size="small"
          color="primary"
          onClick={() => navigate(`/records/add?member_id=${id}`)}
        >
          <AddOutline /> 添加记录
        </Button>
        <Button
          size="small"
          color="default"
          onClick={() => navigate(`/symptoms/add?member_id=${id}`)}
        >
          <AddOutline /> 记录症状
        </Button>
      </div>

      <Tabs defaultActiveKey="records">
        <Tabs.Tab title={`医疗记录 (${records.length})`} key="records">
          {loading ? (
            <div className="loading-container">
              <SpinLoading color="primary" />
            </div>
          ) : records.length === 0 ? (
            <Empty description="暂无医疗记录" />
          ) : (
            <List>
              {records.map((record) => (
                <List.Item
                  key={record.id}
                  description={
                    <>
                      {record.hospital && <span>{record.hospital}</span>}
                      {record.visit_date && (
                        <span> · {dayjs(record.visit_date).format('YYYY-MM-DD')}</span>
                      )}
                    </>
                  }
                  onClick={() => navigate(`/records/${record.id}`)}
                  arrow
                  extra={<Tag color="primary">{RECORD_TYPE_LABELS[record.type]}</Tag>}
                >
                  {record.title || RECORD_TYPE_LABELS[record.type]}
                </List.Item>
              ))}
            </List>
          )}
        </Tabs.Tab>

        <Tabs.Tab title={`症状日记 (${symptoms.length})`} key="symptoms">
          {loading ? (
            <div className="loading-container">
              <SpinLoading color="primary" />
            </div>
          ) : symptoms.length === 0 ? (
            <Empty description="暂无症状记录" />
          ) : (
            <List>
              {symptoms.map((log) => (
                <List.Item
                  key={log.id}
                  description={
                    <>
                      {log.description && <span>{log.description}</span>}
                      <span> · {dayjs(log.logged_at).format('YYYY-MM-DD HH:mm')}</span>
                    </>
                  }
                  extra={
                    log.severity && (
                      <Tag color={log.severity > 6 ? 'danger' : log.severity > 3 ? 'warning' : 'success'}>
                        {log.severity}/10
                      </Tag>
                    )
                  }
                >
                  {log.symptom}
                </List.Item>
              ))}
            </List>
          )}
        </Tabs.Tab>
      </Tabs>
    </div>
  );
}
