import assert from 'node:assert/strict'
import test from 'node:test'
import { requirements, dollars, durationCost, heldSeconds } from '../src/laptop.ts'

test('text quotes send only criteria and summaries use the long measurement', () => {
  for (const task of ['ask', 'code', 'translate', 'summarize']) {
    assert.deepEqual(requirements(task, 60, 'llama3.2:1b', 'normal'), {
      kind: 'answer', model_id: 'llama3.2:1b', feel: 'normal', sample: task === 'summarize' ? 'long' : 'short',
    })
  }
  assert.equal(requirements('ask', 60, '', 'any').model_id, null)
  assert.deepEqual(requirements('train', 5, 'llama3.2:1b', 'fast'), { kind: 'train', seconds: 5 })
})

test('session and tiny training estimates use the saved hourly rate, including zero', () => {
  assert.equal(dollars(0), '$0.00')
  assert.equal(dollars(0.0351), '$0.0351')
  assert.equal(durationCost(0.30, 600), '$0.05')
  assert.equal(durationCost(0.30, 5), '$0.000417')
  assert.equal(durationCost(0.0001, 5), '<$0.000001')
  assert.equal(durationCost(0, 5), '$0.00')
})

test('receipt stops at the recorded return or the session limit', () => {
  const seconds = end => heldSeconds({ minutes: 10 }, '2026-12-12T18:00:00Z', '2026-12-12T' + end + 'Z')
  assert.equal(seconds('18:00:59'), 59)
  assert.equal(seconds('18:11:00'), 600)
  assert.equal(seconds('17:59:59'), 0)
})
