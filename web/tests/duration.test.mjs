import assert from 'node:assert/strict'
import test from 'node:test'
import { defaultLength, maxAmount, spoken, toPeriods, unitsFor } from '../src/duration.ts'

test('units follow the server period', () => {
  assert.deepEqual(unitsFor(10), ['minutes', 'hours', 'days'])
  assert.deepEqual(unitsFor(10080), ['weeks'])
  assert.deepEqual(unitsFor(60), ['hours', 'days', 'weeks'])
})

test('a length becomes whole periods, rounded up', () => {
  assert.equal(toPeriods(30, 'minutes', 10), 3)
  assert.equal(toPeriods(25, 'minutes', 10), 3)
  assert.equal(toPeriods(2, 'hours', 10), 12)
  assert.equal(toPeriods(1, 'days', 10), 144)
  assert.equal(toPeriods(3, 'weeks', 10080), 3)
  assert.equal(toPeriods(0, 'hours', 10), 1)
  assert.equal(maxAmount('hours', 10), 86)
  assert.ok(toPeriods(maxAmount('days', 10), 'days', 10) <= 520)
})

test('defaults and plain words', () => {
  assert.deepEqual(defaultLength(10), { amount: 30, unit: 'minutes' })
  assert.deepEqual(defaultLength(10080), { amount: 1, unit: 'weeks' })
  assert.equal(spoken(3, 10), '30 minutes')
  assert.equal(spoken(12, 10), '2 hours')
  assert.equal(spoken(144, 10), '1 day')
  assert.equal(spoken(2, 10080), '2 weeks')
})
