import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { List, Card, Button, Empty, Avatar, Tag, SpinLoading } from 'antd-mobile';
import {
  AddOutline,
  UserOutline,
  RightOutline,
  HeartOutline,
} from 'antd-mobile-icons';
import { useStore } from '../stores/useStore';
import dayjs from 'dayjs';

export default function Home() {
  const navigate = useNavigate();
  const { members, loadingMembers, fetchMembers, records, fetchRecords } = useStore();

  useEffect(() => {
    fetchMembers();
    fetchRecords();
  }, []);

  const recentRecords = records.slice(0, 5);

  if (loadingMembers) {
    return (
      <div className="loading-container">
        <SpinLoading color="primary" />
      </div>
    );
  }

  return (
    <div className="page home-page">
      <header className="page-header">
        <h1>家庭医生</h1>
        <p>家庭健康记录管理</p>
      </header>

      <section className="section">
        <div className="section-header">
          <h2>家庭成员</h2>
          <Button
            size="small"
            color="primary"
            fill="none"
            onClick={() => navigate('/members/add')}
          >
            <AddOutline /> 添加
          </Button>
        </div>

        {members.length === 0 ? (
          <Empty description="还没有添加家庭成员" />
        ) : (
          <div className="member-grid">
            {members.map((member) => (
              <Card
                key={member.id}
                className="member-card"
                onClick={() => navigate(`/members/${member.id}`)}
              >
                <div className="member-card-content">
                  <Avatar
                    style={{
                      '--size': '48px',
                      '--border-radius': '50%',
                      backgroundColor: member.gender === 'female' ? '#ff6b9d' : '#4a90d9',
                    }}
                  >
                    {member.name[0]}
                  </Avatar>
                  <div className="member-info">
                    <h3>{member.name}</h3>
                    <span className="relation">{member.relation || '家庭成员'}</span>
                  </div>
                  <RightOutline className="arrow" />
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>

      <section className="section">
        <div className="section-header">
          <h2>最近记录</h2>
          <Button
            size="small"
            color="primary"
            fill="none"
            onClick={() => navigate('/records')}
          >
            查看全部
          </Button>
        </div>

        {recentRecords.length === 0 ? (
          <Empty description="暂无医疗记录" />
        ) : (
          <List>
            {recentRecords.map((record) => (
              <List.Item
                key={record.id}
                prefix={<HeartOutline style={{ fontSize: 24, color: '#ff6b6b' }} />}
                description={`${record.member_name} · ${dayjs(record.visit_date || record.created_at).format('YYYY-MM-DD')}`}
                onClick={() => navigate(`/records/${record.id}`)}
                arrow
              >
                {record.title || record.type}
                {record.hospital && <Tag color="primary" style={{ marginLeft: 8 }}>{record.hospital}</Tag>}
              </List.Item>
            ))}
          </List>
        )}
      </section>

      <section className="quick-actions">
        <Button
          block
          color="primary"
          size="large"
          onClick={() => navigate('/records/add')}
        >
          <AddOutline /> 添加医疗记录
        </Button>
        <Button
          block
          color="default"
          size="large"
          onClick={() => navigate('/symptoms/add')}
          style={{ marginTop: 12 }}
        >
          <HeartOutline /> 记录不适症状
        </Button>
      </section>
    </div>
  );
}
