import { describe, it, expect } from 'vitest';
import { RECORD_TYPE_LABELS, RELATIONS, BLOOD_TYPES } from '../index';

describe('types constants', () => {
  it('RECORD_TYPE_LABELS has all expected types', () => {
    expect(RECORD_TYPE_LABELS).toHaveProperty('prescription', '处方');
    expect(RECORD_TYPE_LABELS).toHaveProperty('examination', '检查');
    expect(RECORD_TYPE_LABELS).toHaveProperty('diagnosis', '诊断');
    expect(RECORD_TYPE_LABELS).toHaveProperty('report', '体检报告');
    expect(RECORD_TYPE_LABELS).toHaveProperty('symptom', '症状记录');
    expect(Object.keys(RECORD_TYPE_LABELS)).toHaveLength(5);
  });

  it('RELATIONS is a non-empty string array', () => {
    expect(RELATIONS.length).toBeGreaterThan(0);
    RELATIONS.forEach((r) => expect(typeof r).toBe('string'));
    expect(RELATIONS).toContain('本人');
    expect(RELATIONS).toContain('配偶');
  });

  it('BLOOD_TYPES is a non-empty string array', () => {
    expect(BLOOD_TYPES.length).toBeGreaterThan(0);
    BLOOD_TYPES.forEach((b) => expect(typeof b).toBe('string'));
    expect(BLOOD_TYPES).toContain('A型');
    expect(BLOOD_TYPES).toContain('O型');
  });
});
