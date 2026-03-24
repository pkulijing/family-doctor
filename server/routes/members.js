import { Router } from 'express';
import supabase from '../models/database.js';

const router = Router();

// 获取所有家庭成员
router.get('/', async (req, res) => {
  const { data, error } = await supabase
    .from('members')
    .select('*')
    .order('created_at');

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 获取单个成员详情
router.get('/:id', async (req, res) => {
  const { data, error } = await supabase
    .from('members')
    .select('*')
    .eq('id', req.params.id)
    .single();

  if (error) return res.status(404).json({ success: false, message: '成员不存在' });
  res.json({ success: true, data });
});

// 添加家庭成员
router.post('/', async (req, res) => {
  const { name, relation, gender, birthday, blood_type, allergies, chronic_diseases } = req.body;

  const { data, error } = await supabase
    .from('members')
    .insert({ name, relation, gender, birthday: birthday || null, blood_type, allergies, chronic_diseases })
    .select()
    .single();

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 更新家庭成员
router.put('/:id', async (req, res) => {
  const { name, relation, gender, birthday, blood_type, allergies, chronic_diseases } = req.body;

  const { data, error } = await supabase
    .from('members')
    .update({ name, relation, gender, birthday: birthday || null, blood_type, allergies, chronic_diseases })
    .eq('id', req.params.id)
    .select()
    .single();

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 删除家庭成员
router.delete('/:id', async (req, res) => {
  const { error } = await supabase
    .from('members')
    .delete()
    .eq('id', req.params.id);

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, message: '删除成功' });
});

// 获取成员的所有医疗记录
router.get('/:id/records', async (req, res) => {
  const { data, error } = await supabase
    .from('medical_records')
    .select('*')
    .eq('member_id', req.params.id)
    .order('visit_date', { ascending: false, nullsFirst: false })
    .order('created_at', { ascending: false });

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 获取成员的症状日记
router.get('/:id/symptoms', async (req, res) => {
  const { data, error } = await supabase
    .from('symptom_logs')
    .select('*')
    .eq('member_id', req.params.id)
    .order('logged_at', { ascending: false });

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 获取成员的用药记录
router.get('/:id/medications', async (req, res) => {
  const { data, error } = await supabase
    .from('medications')
    .select('*')
    .eq('member_id', req.params.id)
    .order('is_active', { ascending: false })
    .order('start_date', { ascending: false, nullsFirst: false });

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

export default router;
