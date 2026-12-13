import assert from 'node:assert/strict'
import test from 'node:test'
import { compareRates, requirements, dollars, durationCost, heldSeconds } from '../src/laptop.ts'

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

function comparison(rate, rates, model = null, count = rates.length + 1) {
  return compareRates({
    best: { name: 'First', model_id: model, quote: {
      price_per_hour: rate, minutes: 10, seconds: model ? null : 10,
    } },
    alternatives: rates.map(([price, id], index) => ({
      name: 'Option ' + (index + 2), price_per_hour: price, model_id: id ?? null,
    })),
    counts: { available: count },
  })
}

test('training uses the same run length for every rate and the next rate for savings', () => {
  const result = comparison(5, [[6], [8]])
  assert.equal(result.seconds, 10)
  assert.deepEqual(result.rows.map(row => durationCost(row.price_per_hour, result.seconds)), ['$0.0139', '$0.0167', '$0.0222'])
  assert.deepEqual(result.savings, { name: 'Option 2', reference: 6, amount: 1, percent: '16.7%' })
  assert.equal(comparison(5, [[8]]).savings.percent, '37.5%')
})

test('a text quote compares the same model for a full session even with Any model selected', () => {
  const result = comparison(5, [[6, 'b'], [8, 'a']], 'a')
  assert.equal(result.seconds, 600)
  assert.equal(result.savings.name, 'Option 3')
  assert.equal(result.savings.percent, '37.5%')
  assert.equal(comparison(5, [[6, 'b']], 'a').savings, null)
  assert.equal(comparison(5, [[5, 'b'], [8, 'a']], 'a').savings, null)
})

test('a tie, including two free offers, never advertises savings over a more expensive laptop', () => {
  for (const rate of [0, 5]) {
    const result = comparison(rate, [[rate], [8]])
    assert.equal(result.tied, true)
    assert.equal(result.savings, null)
  }
})

test('percentages distinguish tiny savings, nearly free and genuinely free offers', () => {
  assert.equal(comparison(9.9999, [[10]]).savings.percent, '<0.1%')
  assert.equal(comparison(0.0001, [[10]]).savings.percent, '>99.9%')
  assert.equal(comparison(0, [[10]]).savings.percent, '100%')
})

test('a capped preview keeps the server total and a single option makes no saving claim', () => {
  assert.equal(comparison(1, [[2], [3], [4]], null, 11).available, 11)
  assert.equal(comparison(1, []).savings, null)
  assert.equal(compareRates({ best: null, alternatives: [], counts: {} }), null)
})
