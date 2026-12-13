import test from 'node:test'
import assert from 'node:assert/strict'
import { headcount, read, splitPrecision, statedUsers } from '../src/ask.ts'
import { W } from '../src/words.ts'
import { toWorkload } from '../src/workload.ts'

const simultaneous = { users: 200, daily: undefined }
const daily = { users: 6, daily: 200 }

for (const text of [
  '200 people at a time', '200 AT A TIME', '200 people at once',
  '200 concurrent users', '200 simultaneous users', '200 users at the same moment',
  '200 people at   any given time', '200 people at the same time',
]) {
  test(text + ' overrides the daily setting', () => {
    assert.equal(statedUsers(text), 200)
    assert.deepEqual(headcount(text, read(text, [], null).users, true, 5), simultaneous)
  })
}

for (const text of ['200 people a day', '200 people per day', '200 daily users']) {
  test(text + ' overrides the simultaneous setting', () => {
    assert.equal(statedUsers(text), 200)
    assert.deepEqual(headcount(text, read(text, [], 'users').users, false, 5), daily)
  })
}

test('bare numbers follow the selected units', () => {
  assert.equal(statedUsers('200'), undefined)
  assert.deepEqual(headcount('200', 200, true, 5), daily)
  assert.deepEqual(headcount('200', 200, false, 5), simultaneous)
  assert.equal(headcount('1,000', 1000, true, 5).users, 30)
  assert.equal(headcount('200', 200, true, 10).users, 12)
})

test('an ambiguous count requires clarification', () => {
  assert.equal(headcount('500 per day and 200 at a time', 500, true, 5), null)
})

test('the selected precision and simultaneous count reach the form unchanged', () => {
  const q = { kind: 'chat', model_id: 'llama-3.3-70b', users: 200, feel: 'normal', budget: '', periods: 4 }
  assert.equal(toWorkload(q).bits, 16)
  for (const bits of [4, 8, 16]) {
    const form = toWorkload(q, bits)
    assert.equal(form.bits, bits)
    assert.equal(form.users_at_peak, 200)
    assert.ok(W.sell.talk.storedAs[form.bits].includes('(' + bits + '-bit)'))
  }
})

test('precision alone never answers the people question', () => {
  for (const text of ['16-bit only', 'FP16', '16 bits', '4-bit', '8-bit', 'INT8', 'BF16']) {
    assert.equal(read(text, [], 'users').users, undefined)
  }
  assert.equal(read('16', [], 'users').users, 16)
})

test('full precision is separate from the number of simultaneous users', () => {
  for (const text of ['FP16', '16-bit', 'full precision', 'no quantization', 'without quantisation']) {
    const { fullSize, words } = splitPrecision(text + ' for 200 people at a time')
    assert.equal(fullSize, true)
    assert.equal(statedUsers(words), 200)
  }
  assert.equal(splitPrecision('8-bit').fullSize, false)
})
