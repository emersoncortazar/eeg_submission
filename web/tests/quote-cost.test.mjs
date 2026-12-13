import test from 'node:test'
import assert from 'node:assert/strict'
import { MONTH_HOURS, quoteMoney, runtimeCost } from '../src/quote.ts'

test('the hourly price already includes every GPU', () => {
  assert.equal(MONTH_HOURS, 720)
  assert.equal(runtimeCost(9, '720'), 6480)
  assert.equal(runtimeCost(9, '160'), 1440)
  assert.equal(runtimeCost(9, '0'), 0)
})

test('totals keep cents without rounding to whole dollars', () => {
  assert.equal(quoteMoney(runtimeCost(.79, '720')), '$568.80')
  assert.equal(quoteMoney(runtimeCost(.29, '3')), '$0.87')
  assert.equal(quoteMoney(6480), '$6,480')
  assert.equal(quoteMoney(99.999999999), '$100')
})

test('empty, fractional and out-of-month hours never display a total', () => {
  for (const text of ['', ' ', '3.5', '721', '-1', '1e2', 'NaN']) {
    assert.equal(runtimeCost(9, text), null)
  }
})
