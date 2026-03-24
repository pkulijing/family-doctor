import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Form,
  Input,
  Button,
  Picker,
  DatePicker,
  TextArea,
  NavBar,
  Toast,
  SpinLoading,
} from 'antd-mobile';
import { useStore } from '../stores/useStore';
import { RELATIONS, BLOOD_TYPES } from '../types';
import dayjs from 'dayjs';

export default function MemberForm() {
  const navigate = useNavigate();
  const { id } = useParams();
  const isEdit = !!id;

  const { members, addMember, updateMember, fetchMembers } = useStore();
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();

  const member = isEdit ? members.find((m) => m.id === id) : null;

  useEffect(() => {
    if (isEdit && !member) {
      fetchMembers();
    }
  }, [isEdit, member]);

  useEffect(() => {
    if (member) {
      form.setFieldsValue({
        name: member.name,
        relation: member.relation ? [member.relation] : undefined,
        gender: member.gender ? [member.gender === 'male' ? '男' : '女'] : undefined,
        birthday: member.birthday ? new Date(member.birthday) : undefined,
        blood_type: member.blood_type ? [member.blood_type] : undefined,
        allergies: member.allergies,
        chronic_diseases: member.chronic_diseases,
      });
    }
  }, [member]);

  const handleSubmit = async () => {
    const values = form.getFieldsValue();
    setLoading(true);

    try {
      const data = {
        name: values.name,
        relation: values.relation?.[0],
        gender: values.gender?.[0] === '男' ? 'male' : values.gender?.[0] === '女' ? 'female' : undefined,
        birthday: values.birthday ? dayjs(values.birthday).format('YYYY-MM-DD') : undefined,
        blood_type: values.blood_type?.[0],
        allergies: values.allergies,
        chronic_diseases: values.chronic_diseases,
      };

      if (isEdit) {
        await updateMember(id!, data);
        Toast.show({ content: '更新成功' });
      } else {
        await addMember(data);
        Toast.show({ content: '添加成功' });
      }
      navigate(-1);
    } catch (e) {
      Toast.show({ content: '操作失败' });
    } finally {
      setLoading(false);
    }
  };

  if (isEdit && !member) {
    return (
      <div className="loading-container">
        <SpinLoading color="primary" />
      </div>
    );
  }

  return (
    <div className="page">
      <NavBar onBack={() => navigate(-1)}>
        {isEdit ? '编辑成员' : '添加成员'}
      </NavBar>

      <Form
        form={form}
        layout="horizontal"
        footer={
          <Button
            block
            type="submit"
            color="primary"
            size="large"
            loading={loading}
            onClick={handleSubmit}
          >
            {isEdit ? '保存修改' : '添加成员'}
          </Button>
        }
      >
        <Form.Header>基本信息</Form.Header>

        <Form.Item name="name" label="姓名" rules={[{ required: true, message: '请输入姓名' }]}>
          <Input placeholder="请输入姓名" />
        </Form.Item>

        <Form.Item name="relation" label="关系" trigger="onConfirm" onClick={(e, pickerRef) => pickerRef.current?.open()}>
          <Picker columns={[RELATIONS.map((r) => ({ label: r, value: r }))]}>
            {(items) => items?.[0]?.label || '请选择关系'}
          </Picker>
        </Form.Item>

        <Form.Item name="gender" label="性别" trigger="onConfirm" onClick={(e, pickerRef) => pickerRef.current?.open()}>
          <Picker columns={[[{ label: '男', value: '男' }, { label: '女', value: '女' }]]}>
            {(items) => items?.[0]?.label || '请选择性别'}
          </Picker>
        </Form.Item>

        <Form.Item name="birthday" label="生日" trigger="onConfirm" onClick={(e, datePickerRef) => datePickerRef.current?.open()}>
          <DatePicker max={new Date()}>
            {(value) => (value ? dayjs(value).format('YYYY-MM-DD') : '请选择生日')}
          </DatePicker>
        </Form.Item>

        <Form.Item name="blood_type" label="血型" trigger="onConfirm" onClick={(e, pickerRef) => pickerRef.current?.open()}>
          <Picker columns={[BLOOD_TYPES.map((b) => ({ label: b, value: b }))]}>
            {(items) => items?.[0]?.label || '请选择血型'}
          </Picker>
        </Form.Item>

        <Form.Header>健康信息（选填）</Form.Header>

        <Form.Item name="allergies" label="过敏史">
          <TextArea placeholder="如：青霉素、花粉等" rows={2} />
        </Form.Item>

        <Form.Item name="chronic_diseases" label="慢性病">
          <TextArea placeholder="如：高血压、糖尿病等" rows={2} />
        </Form.Item>
      </Form>
    </div>
  );
}
