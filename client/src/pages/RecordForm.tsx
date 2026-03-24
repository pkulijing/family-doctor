import { useEffect, useState, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Form,
  Input,
  Button,
  Picker,
  DatePicker,
  TextArea,
  NavBar,
  Toast,
  ImageUploader,
  type ImageUploadItem,
} from 'antd-mobile';
import { useStore } from '../stores/useStore';
import { RECORD_TYPE_LABELS, type RecordType } from '../types';
import dayjs from 'dayjs';

const RECORD_TYPES: { label: string; value: RecordType }[] = [
  { label: '处方', value: 'prescription' },
  { label: '检查结果', value: 'examination' },
  { label: '诊断报告', value: 'diagnosis' },
  { label: '体检报告', value: 'report' },
  { label: '症状记录', value: 'symptom' },
];

export default function RecordForm() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const defaultMemberId = searchParams.get('member_id');

  const { members, fetchMembers, addRecord } = useStore();
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();
  const [images, setImages] = useState<ImageUploadItem[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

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
    if (!values.type?.[0]) {
      Toast.show({ content: '请选择记录类型' });
      return;
    }

    setLoading(true);

    try {
      const formData = new FormData();
      formData.append('member_id', values.member_id[0]);
      formData.append('type', values.type[0]);
      if (values.title) formData.append('title', values.title);
      if (values.hospital) formData.append('hospital', values.hospital);
      if (values.department) formData.append('department', values.department);
      if (values.doctor) formData.append('doctor', values.doctor);
      if (values.visit_date) {
        formData.append('visit_date', dayjs(values.visit_date).format('YYYY-MM-DD'));
      }
      if (values.content) formData.append('content', values.content);

      // 添加图片
      for (const img of images) {
        if (img.file) {
          formData.append('images', img.file);
        }
      }

      await addRecord(formData);
      Toast.show({ content: '添加成功' });
      navigate(-1);
    } catch (e) {
      Toast.show({ content: '添加失败' });
    } finally {
      setLoading(false);
    }
  };

  const handleImageUpload = async (file: File): Promise<ImageUploadItem> => {
    return {
      url: URL.createObjectURL(file),
      file,
    };
  };

  return (
    <div className="page">
      <NavBar onBack={() => navigate(-1)}>添加医疗记录</NavBar>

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
          <Picker
            columns={[members.map((m) => ({ label: m.name, value: m.id }))]}
          >
            {(value) => {
              const member = members.find((m) => m.id === value?.[0]);
              return member?.name || '请选择成员';
            }}
          </Picker>
        </Form.Item>

        <Form.Item
          name="type"
          label="类型"
          rules={[{ required: true }]}
          trigger="onConfirm"
          onClick={(e, pickerRef) => pickerRef.current?.open()}
        >
          <Picker columns={[RECORD_TYPES]}>
            {(value) => {
              const type = RECORD_TYPES.find((t) => t.value === value?.[0]);
              return type?.label || '请选择类型';
            }}
          </Picker>
        </Form.Item>

        <Form.Item name="title" label="标题">
          <Input placeholder="如：感冒发烧、年度体检" />
        </Form.Item>

        <Form.Item
          name="visit_date"
          label="日期"
          trigger="onConfirm"
          onClick={(e, datePickerRef) => datePickerRef.current?.open()}
        >
          <DatePicker max={new Date()}>
            {(value) => (value ? dayjs(value).format('YYYY-MM-DD') : '请选择日期')}
          </DatePicker>
        </Form.Item>

        <Form.Header>就诊信息（选填）</Form.Header>

        <Form.Item name="hospital" label="医院">
          <Input placeholder="如：北京协和医院" />
        </Form.Item>

        <Form.Item name="department" label="科室">
          <Input placeholder="如：内科、外科" />
        </Form.Item>

        <Form.Item name="doctor" label="医生">
          <Input placeholder="主治医生姓名" />
        </Form.Item>

        <Form.Header>详细内容</Form.Header>

        <Form.Item name="content" label="描述">
          <TextArea placeholder="记录诊断结果、用药建议等" rows={4} />
        </Form.Item>

        <Form.Item label="上传图片">
          <ImageUploader
            value={images}
            onChange={setImages}
            upload={handleImageUpload}
            multiple
            maxCount={10}
          />
        </Form.Item>
      </Form>
    </div>
  );
}
