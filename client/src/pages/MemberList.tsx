import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { List, Avatar, Button, Empty, SwipeAction, Dialog, Toast, SpinLoading } from 'antd-mobile';
import { AddOutline } from 'antd-mobile-icons';
import { useStore } from '../stores/useStore';

export default function MemberList() {
  const navigate = useNavigate();
  const { members, loadingMembers, fetchMembers, deleteMember } = useStore();

  useEffect(() => {
    fetchMembers();
  }, []);

  const handleDelete = async (id: string, name: string) => {
    const result = await Dialog.confirm({
      content: `确定要删除 ${name} 吗？相关的医疗记录也会被删除。`,
    });
    if (result) {
      try {
        await deleteMember(id);
        Toast.show({ content: '删除成功' });
      } catch (e) {
        Toast.show({ content: '删除失败' });
      }
    }
  };

  if (loadingMembers) {
    return (
      <div className="loading-container">
        <SpinLoading color="primary" />
      </div>
    );
  }

  return (
    <div className="page">
      <header className="page-header">
        <h1>家庭成员</h1>
        <Button color="primary" fill="none" onClick={() => navigate('/members/add')}>
          <AddOutline /> 添加
        </Button>
      </header>

      {members.length === 0 ? (
        <Empty description="还没有添加家庭成员" style={{ padding: '64px 0' }}>
          <Button color="primary" onClick={() => navigate('/members/add')}>
            添加第一位成员
          </Button>
        </Empty>
      ) : (
        <List>
          {members.map((member) => (
            <SwipeAction
              key={member.id}
              rightActions={[
                {
                  key: 'delete',
                  text: '删除',
                  color: 'danger',
                  onClick: () => handleDelete(member.id, member.name),
                },
              ]}
            >
              <List.Item
                prefix={
                  <Avatar
                    style={{
                      '--size': '40px',
                      '--border-radius': '50%',
                      backgroundColor: member.gender === 'female' ? '#ff6b9d' : '#4a90d9',
                    }}
                  >
                    {member.name[0]}
                  </Avatar>
                }
                description={
                  <>
                    {member.relation && <span>{member.relation}</span>}
                    {member.blood_type && <span> · {member.blood_type}</span>}
                    {member.birthday && <span> · {member.birthday}</span>}
                  </>
                }
                onClick={() => navigate(`/members/${member.id}`)}
                arrow
              >
                {member.name}
              </List.Item>
            </SwipeAction>
          ))}
        </List>
      )}
    </div>
  );
}
