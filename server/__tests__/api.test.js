import { describe, it, expect, vi, beforeAll, afterAll } from 'vitest';

// Mock Supabase before importing anything else
vi.mock('../models/database.js', () => {
  const members = [
    { id: '1', name: '张三', relation: '本人', gender: 'male', birthday: null, blood_type: 'A型', allergies: null, chronic_diseases: null, avatar: null, created_at: '2026-01-01', updated_at: '2026-01-01' },
    { id: '2', name: '李四', relation: '配偶', gender: 'female', birthday: null, blood_type: 'O型', allergies: '青霉素', chronic_diseases: null, avatar: null, created_at: '2026-01-01', updated_at: '2026-01-01' },
  ];

  const records = [
    { id: 'r1', member_id: '1', type: 'diagnosis', title: '感冒', hospital: '协和', department: '内科', doctor: '王医生', visit_date: '2026-03-01', content: '普通感冒', ocr_raw: null, images: [], tags: [], created_at: '2026-03-01', updated_at: '2026-03-01', members: { name: '张三' } },
  ];

  const symptoms = [
    { id: 's1', member_id: '1', symptom: '头痛', severity: 5, body_parts: ['头部'], description: '持续性', triggers: null, relief_methods: null, logged_at: '2026-03-20', created_at: '2026-03-20', members: { name: '张三' } },
  ];

  const mockFrom = (table) => {
    const data = { members, medical_records: records, symptom_logs: symptoms }[table] || [];
    const chain = {
      select: () => chain,
      insert: (row) => {
        chain._data = [{ id: 'new-id', ...row, created_at: '2026-01-01', updated_at: '2026-01-01' }];
        return chain;
      },
      update: () => chain,
      delete: () => chain,
      eq: () => chain,
      order: () => chain,
      single: () => {
        const d = chain._data || data;
        return Promise.resolve({ data: d[0] || null, error: null });
      },
      then: (resolve) => {
        const d = chain._data || data;
        return resolve({ data: d, error: null });
      },
      _data: null,
    };
    // Make the chain thenable for await
    chain[Symbol.toStringTag] = 'Promise';
    return chain;
  };

  return { default: { from: mockFrom } };
});

// Now import the app
const { default: express } = await import('express');
const { default: cors } = await import('cors');
const { default: membersRouter } = await import('../routes/members.js');
const { default: recordsRouter } = await import('../routes/records.js');
const { default: symptomsRouter } = await import('../routes/symptoms.js');

// Create a test app
const app = express();
app.use(cors());
app.use(express.json());
app.use('/api/members', membersRouter);
app.use('/api/records', recordsRouter);
app.use('/api/symptoms', symptomsRouter);

let server;
let baseUrl;

beforeAll(async () => {
  server = app.listen(0); // random port
  const port = server.address().port;
  baseUrl = `http://localhost:${port}`;
});

afterAll(() => {
  server?.close();
});

describe('Members API', () => {
  it('GET /api/members returns member list', async () => {
    const res = await fetch(`${baseUrl}/api/members`);
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
    expect(body.data).toBeInstanceOf(Array);
    expect(body.data.length).toBe(2);
    expect(body.data[0].name).toBe('张三');
  });

  it('GET /api/members/:id returns single member', async () => {
    const res = await fetch(`${baseUrl}/api/members/1`);
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
    expect(body.data.name).toBe('张三');
  });

  it('POST /api/members creates a member', async () => {
    const res = await fetch(`${baseUrl}/api/members`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: '王五', relation: '父亲', gender: 'male' }),
    });
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
    expect(body.data.name).toBe('王五');
  });

  it('DELETE /api/members/:id succeeds', async () => {
    const res = await fetch(`${baseUrl}/api/members/1`, { method: 'DELETE' });
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
  });
});

describe('Records API', () => {
  it('GET /api/records returns record list with member names', async () => {
    const res = await fetch(`${baseUrl}/api/records`);
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
    expect(body.data).toBeInstanceOf(Array);
    expect(body.data[0]).toHaveProperty('member_name');
  });
});

describe('Symptoms API', () => {
  it('GET /api/symptoms returns symptom list with member names', async () => {
    const res = await fetch(`${baseUrl}/api/symptoms`);
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
    expect(body.data).toBeInstanceOf(Array);
    expect(body.data[0]).toHaveProperty('member_name');
  });

  it('POST /api/symptoms creates a symptom log', async () => {
    const res = await fetch(`${baseUrl}/api/symptoms`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        member_id: '1',
        symptom: '头痛',
        severity: 6,
        body_parts: ['头部'],
      }),
    });
    const body = await res.json();
    expect(res.status).toBe(200);
    expect(body.success).toBe(true);
  });
});
