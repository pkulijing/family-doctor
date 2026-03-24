import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  NavBar,
  Card,
  Tag,
  Image,
  ImageViewer,
  SpinLoading,
} from 'antd-mobile';
import { recordApi } from '../api';
import type { MedicalRecord } from '../types';
import { RECORD_TYPE_LABELS } from '../types';
import dayjs from 'dayjs';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:3001';

export default function RecordDetail() {
  const navigate = useNavigate();
  const { id } = useParams();

  const [record, setRecord] = useState<MedicalRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [imageViewerVisible, setImageViewerVisible] = useState(false);
  const [currentImageIndex, setCurrentImageIndex] = useState(0);

  useEffect(() => {
    loadRecord();
  }, [id]);

  const loadRecord = async () => {
    if (!id) return;
    setLoading(true);
    try {
      const res = await recordApi.getById(id);
      setRecord(res.data.data);
    } finally {
      setLoading(false);
    }
  };

  if (loading || !record) {
    return (
      <div className="loading-container">
        <SpinLoading color="primary" />
      </div>
    );
  }

  const imageUrls = record.images.map((img) =>
    img.startsWith('http') ? img : `${API_BASE}${img}`
  );

  return (
    <div className="page record-detail-page">
      <NavBar onBack={() => navigate(-1)}>记录详情</NavBar>

      <Card className="record-card">
        <div className="record-header">
          <h2>{record.title || RECORD_TYPE_LABELS[record.type]}</h2>
          <Tag color="primary">{RECORD_TYPE_LABELS[record.type]}</Tag>
        </div>

        <div className="record-meta">
          <div className="meta-item">
            <span className="label">成员:</span>
            <span className="value">{record.member_name}</span>
          </div>
          {record.visit_date && (
            <div className="meta-item">
              <span className="label">日期:</span>
              <span className="value">{dayjs(record.visit_date).format('YYYY年MM月DD日')}</span>
            </div>
          )}
          {record.hospital && (
            <div className="meta-item">
              <span className="label">医院:</span>
              <span className="value">{record.hospital}</span>
            </div>
          )}
          {record.department && (
            <div className="meta-item">
              <span className="label">科室:</span>
              <span className="value">{record.department}</span>
            </div>
          )}
          {record.doctor && (
            <div className="meta-item">
              <span className="label">医生:</span>
              <span className="value">{record.doctor}</span>
            </div>
          )}
        </div>

        {record.content && (
          <div className="record-content">
            <h3>详细内容</h3>
            <p>{record.content}</p>
          </div>
        )}

        {imageUrls.length > 0 && (
          <div className="record-images">
            <h3>相关图片</h3>
            <div className="image-grid">
              {imageUrls.map((url, index) => (
                <Image
                  key={index}
                  src={url}
                  fit="cover"
                  width={100}
                  height={100}
                  onClick={() => {
                    setCurrentImageIndex(index);
                    setImageViewerVisible(true);
                  }}
                  style={{ borderRadius: 8, cursor: 'pointer' }}
                />
              ))}
            </div>
          </div>
        )}

        <div className="record-footer">
          <span>创建于 {dayjs(record.created_at).format('YYYY-MM-DD HH:mm')}</span>
        </div>
      </Card>

      <ImageViewer.Multi
        images={imageUrls}
        visible={imageViewerVisible}
        defaultIndex={currentImageIndex}
        onClose={() => setImageViewerVisible(false)}
      />
    </div>
  );
}
