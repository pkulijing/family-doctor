import { Router } from 'express';
import supabase from '../models/database.js';

const router = Router();

// 获取症状日志
router.get('/', async (req, res) => {
  const { member_id } = req.query;

  let query = supabase
    .from('symptom_logs')
    .select('*, members(name)');

  if (member_id) query = query.eq('member_id', member_id);

  query = query.order('logged_at', { ascending: false });

  const { data, error } = await query;

  if (error) return res.status(500).json({ success: false, message: error.message });

  const symptoms = data.map(({ members: member, ...rest }) => ({
    ...rest,
    member_name: member?.name || '未知'
  }));

  res.json({ success: true, data: symptoms });
});

// 创建症状日志
router.post('/', async (req, res) => {
  const { member_id, symptom, severity, body_parts, description, triggers, relief_methods, logged_at } = req.body;

  const { data, error } = await supabase
    .from('symptom_logs')
    .insert({
      member_id, symptom, severity,
      body_parts: body_parts || [],
      description, triggers, relief_methods,
      logged_at: logged_at || new Date().toISOString()
    })
    .select()
    .single();

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, data });
});

// 删除症状日志
router.delete('/:id', async (req, res) => {
  const { error } = await supabase
    .from('symptom_logs')
    .delete()
    .eq('id', req.params.id);

  if (error) return res.status(500).json({ success: false, message: error.message });
  res.json({ success: true, message: '删除成功' });
});

export default router;
