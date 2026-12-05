import { test } from 'node:test';
import assert from 'node:assert/strict';
import { classifyDoc } from '../../src/lib/cam/classify.ts';
test('classify laeuft', () => {
  const ents = [{ type: 'polyline', pts: [{x:0,y:0},{x:10,y:0},{x:10,y:10},{x:0,y:10}], closed: true }] as any;
  assert.deepEqual(classifyDoc(ents), ['outer']);
});
