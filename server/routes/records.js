import { Router } from 'express';
import multer from 'multer';
import path from 'path';
import { fileURLToPath } from 'url';
import { dirname } from 'path';
import supabase from '../models/database.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const router = Router();

// 配置文件上传
const storage = multer.diskStorage({
  destination: (req, file, cb) => {
    cb(null, path.join(__dirname, '..', 'uploads'));
  },
  filename: (req, file, cb) => {
    const ext = path.extname(file.originalname);
    cb(null, `${Date.now()}-${Math.random().toString(36).slice(2)}${ext}`);
  }
});

const upload = multer({
  storage,
  limits: { fileSize: 10 * 1024 * 1024 },
  fileFilter: (req, file, cb) => {
    const allowedTypes = /jpeg|jpg|png|gif|pdf/;
    const extname = allowedTypes.test(path.extname(file.originalname).toLowerCase());
    const mimetype = allowedTypes.test(file.mimetype);
    if (extname || mimetype) {
      cb(null, true);
    } else {
      cb(new Error('只支持图片和PDF文件'));
    }
  }
});

// 获取所有医疗记录
router.get('/', async (req, res) => {
  const { type, member_id } = req.query;

  let query = supabase
    .from('medical_records')
    .select('*, members(name)');

  if (type) query = query.eq('type', type);
  if (member_id) query = query.eq('member_id', member_id);

  query = query
    .order('visit_date', { ascending: false, nullsFirst: false })
    .order('created_at', { ascending: false });

  const { data, error } = await query;

  if (error) return res.status(500).json({ success: false, message: error.message });

  // 展平 member_name
  const records = data.map(({ members: member, ...rest }) => ({
    ...rest,
    member_name: member?.name || '未知'
  }));

  res.json({ success: true, data: records });
});

// 获取单条记录详情
router.get('/:id', async (req, res) => {
  const { data, error } = await supabase
    .from('medical_records')
    .select('*, members(name)')
    .eq('id', req.params.id)
    .single();

  if (error) return res.status(404).json({ success: false, message: '记录不存在' });

  const { members: member, ...rest } = data;
  res.json({ success: true, data: { ...rest, member_name: member?.name || '未知' } });
});

// 创建医疗记录
router.post('/', upload.array('images', 10), async (req, res) => {
  const {
    member_id, type, title, hospital, department,
    doctor, visit_date, content, ocr_raw, tags
  } = req.body;

  const images = req.files ? req.files.map(f => `/uploads/${f.filename}`) : [];

  const { data, error } = await supabase
    .from('medical_records')
    .insert({
      member_id, type, title, hospital, department,
      doctor, visit_date: visit_date || null, content, ocr_raw,
      images,
      tags: tags ? JSON.parse(tags) : []
    })
    .select()
    .single();

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 更新医疗记录
router.put('/:id', upload.array('images', 10), async (req, res) => {
  const {
    type, title, hospital, department,
    doctor, visit_date, content, ocr_raw, tags, existing_images
  } = req.body;

  let images = existing_images ? JSON.parse(existing_images) : [];
  if (req.files && req.files.length > 0) {
    images = [...images, ...req.files.map(f => `/uploads/${f.filename}`)];
  }

  const { data, error } = await supabase
    .from('medical_records')
    .update({
      type, title, hospital, department,
      doctor, visit_date: visit_date || null, content, ocr_raw,
      images,
      tags: tags ? JSON.parse(tags) : []
    })
    .eq('id', req.params.id)
    .select()
    .single();

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 删除医疗记录
router.delete('/:id', async (req, res) => {
  const { error } = await supabase
    .from('medical_records')
    .delete()
    .eq('id', req.params.id);

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, message: '删除成功' });
});

export default router;
