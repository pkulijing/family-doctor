import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Form,
  Input,
  Button,
  Picker,
  Slider,
  TextArea,
  NavBar,
  Toast,
  Selector,
} from 'antd-mobile';
import { useStore } from '../stores/useStore';

const BODY_PARTS = [
  { label: '头部', value: '头部' },
  { label: '眼睛', value: '眼睛' },
  { label: '耳朵', value: '耳朵' },
  { label: '鼻子', value: '鼻子' },
  { label: '喉咙', value: '喉咙' },
  { label: '胸部', value: '胸部' },
  { label: '腹部', value: '腹部' },
  { label: '背部', value: '背部' },
  { label: '手臂', value: '手臂' },
  { label: '腿部', value: '腿部' },
  { label: '关节', value: '关节' },
  { label: '皮肤', value: '皮肤' },
  { label: '全身', value: '全身' },
];

const COMMON_SYMPTOMS = [
  '头痛', '发烧', '咳嗽', '流鼻涕', '喉咙痛',
  '胃痛', '恶心', '腹泻', '便秘', '疲劳',
  '失眠', '头晕', '皮疹', '过敏', '其他',
];

export default function SymptomForm() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const defaultMemberId = searchParams.get('member_id');

  const { members, fetchMembers, addSymptom } = useStore();
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();
  const [severity, setSeverity] = useState(5);

  useEffect(() => {
    fetchMembers();
    if (defaultMemberId) {
      form.setFieldValue('member_id', [defaultMemberId]);
    }
  }, []);

  const handleSubmit = async () => {
    const values = form.getFieldsValue();

    if (!values.member_id?.[0]) {
      Toast.show({ content: '请选择家庭成员' });
      return;
    }
    if (!values.symptom) {
      Toast.show({ content: '请描述症状' });
      return;
    }

    setLoading(true);

    try {
      await addSymptom({
        member_id: values.member_id[0],
        symptom: values.symptom,
        severity,
        body_parts: values.body_parts || [],
        description: values.description,
        triggers: values.triggers,
        relief_methods: values.relief_methods,
      });
      Toast.show({ content: '记录成功' });
      navigate(-1);
    } catch (e) {
      Toast.show({ content: '记录失败' });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <NavBar onBack={() => navigate(-1)}>记录症状</NavBar>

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
            保存记录
          </Button>
        }
      >
        <Form.Header>基本信息</Form.Header>

        <Form.Item
          name="member_id"
          label="成员"
          rules={[{ required: true }]}
          trigger="onConfirm"
          onClick={(e, pickerRef) => pickerRef.current?.open()}
        >
          <Picker columns={[members.map((m) => ({ label: m.name, value: m.id }))]}>
            {(value) => {
              const member = members.find((m) => m.id === value?.[0]);
              return member?.name || '请选择成员';
            }}
          </Picker>
        </Form.Item>

        <Form.Item name="symptom" label="症状" rules={[{ required: true }]}>
          <Input placeholder="描述症状，如：头痛、发烧" />
        </Form.Item>

        <Form.Item label="严重程度">
          <div style={{ padding: '10px 0' }}>
            <Slider
              value={severity}
              onChange={(v) => setSeverity(v as number)}
              min={1}
              max={10}
              marks={{
                1: '轻微',
                5: '中等',
                10: '严重',
              }}
            />
            <div style={{ textAlign: 'center', marginTop: 8, color: '#666' }}>
              当前: {severity} / 10
            </div>
          </div>
        </Form.Item>

        <Form.Item name="body_parts" label="部位">
          <Selector
            options={BODY_PARTS}
            multiple
            columns={4}
          />
        </Form.Item>

        <Form.Header>详细描述（选填）</Form.Header>

        <Form.Item name="description" label="详情">
          <TextArea placeholder="详细描述症状表现" rows={3} />
        </Form.Item>

        <Form.Item name="triggers" label="诱因">
          <TextArea placeholder="可能的诱发因素" rows={2} />
        </Form.Item>

        <Form.Item name="relief_methods" label="缓解方法">
          <TextArea placeholder="尝试过的缓解方法" rows={2} />
        </Form.Item>
      </Form>
    </div>
  );
}
