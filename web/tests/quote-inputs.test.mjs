import test from 'node:test'
import assert from 'node:assert/strict'
import { hasModelSize, headcount, read, splitPrecision, statedUsers } from '../src/ask.ts'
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

for (const text of ['200 people a day', '200 people per day', '200 daily users', '200 per day', '200/day']) {
  test(text + ' overrides the simultaneous setting', () => {
    assert.equal(statedUsers(text), 200)
    assert.deepEqual(headcount(text, read(text, [], 'users').users, false, 5), daily)
  })
}

test('bare numbers follow the selected units', () => {
  assert.equal(statedUsers('200'), undefined)
  assert.equal(read('200', [], 'users').users, 200)
  assert.equal(read('1k', [], 'users').users, 1000)
  assert.equal(read('1,000', [], 'users').users, 1000)
  assert.equal(read('200', [], 'model_id').users, undefined)
  assert.deepEqual(headcount('200', 200, true, 5), daily)
  assert.deepEqual(headcount('200', 200, false, 5), simultaneous)
  assert.equal(headcount('1,000', 1000, true, 5).users, 30)
  assert.equal(headcount('200', 200, true, 10).users, 12)
})

test('different headcounts require clarification even if only one has explicit units', () => {
  for (const text of ['500 per day and 200 at a time', '1k users, 200 concurrent', '200 or 300 users', 'team of 100 with 20 users']) {
    const { users } = read(text, [], 'users')
    assert.ok(users, text)
    assert.equal(headcount(text, users, true, 5), null, text)
  }
  assert.deepEqual(headcount('200 users, 200 concurrent', 200, true, 5), simultaneous)
  assert.deepEqual(headcount('200 daily users, 5 messages per user', 200, false, 5), daily)
})

test('prices, hardware and running time cannot fill the people field', () => {
  for (const text of ['$500 budget', '4 GPUs', '720 hours', '$500/day', '4 GPUs per day', '720 hours a day']) {
    assert.equal(read(text, [], 'users').users, undefined, text)
    assert.equal(read(text, [], 'users', { users: 500 }).users, undefined, text)
  }
  const text = '$500 budget, 4 GPUs, 720 hours for 200 people'
  assert.equal(read(text, [], 'users').users, 200)
  assert.deepEqual(headcount(text, 200, true, 5), daily)
  assert.deepEqual(read(text, [], 'users', { kind: 'chat', users: 4 }), { kind: 'chat', users: 200 })
  assert.deepEqual(read('two hundred people', [], 'users', { users: 200 }), { users: 200 })
})

test('daily budgets and message rates do not override simultaneous users', () => {
  for (const text of ['$500/day for 30 concurrent users', '30 concurrent users, $500 per day', '30 at once, 5 messages a day']) {
    const { users } = read(text, [], 'users')
    assert.deepEqual(headcount(text, users, true, 5), { users: 30, daily: undefined }, text)
  }
})

test('a model size must match the requested family, including when a reader suggests another one', () => {
  const llama = { id: 'llama-3.1-8b', name: 'Llama 3.1 8B', params_billion: 8.03 }
  const qwen = { id: 'qwen2.5-14b', name: 'Qwen 2.5 14B', params_billion: 14.7 }
  const models = [llama, qwen]
  assert.equal(hasModelSize('Llama 14B'), true)
  assert.equal(hasModelSize('14 billion parameters'), true)
  assert.equal(hasModelSize('$500 budget, 16-bit, 200 users'), false)
  assert.equal(read('Llama 14B', models, 'model_id').model_id, undefined)
  assert.equal(read('Llama 14B', models, 'model_id', { model_id: qwen.id }).model_id, undefined)
  assert.equal(read('Qwen 14B', models, 'model_id').model_id, qwen.id)
  assert.equal(read('14B', models, 'model_id').model_id, qwen.id)
  assert.deepEqual(read('Llama 8B, 200/day', models, 'users', {}), { model_id: llama.id, users: 200 })
})

test('the selected precision and simultaneous count reach the form unchanged', () => {
  const text = 'Chat, Llama 70B, 200 at once, normal speed'
  const llama = { id: 'llama-3.3-70b', name: 'Llama 3.3 70B', params_billion: 70.55 }
  const need = read(text, [llama], 'kind')
  assert.deepEqual(need, { kind: 'chat', model_id: llama.id, users: 200, feel: 'normal' })
  assert.deepEqual(headcount(text, need.users, true, 5), simultaneous)
  const q = { ...need, budget: '', periods: 4 }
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
