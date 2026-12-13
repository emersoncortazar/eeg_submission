import test from 'node:test'
import assert from 'node:assert/strict'
import { hourlyRate, suggestedRate } from '../src/hourlyRate.ts'

test('an explicit free rate differs from a blank or invalid input', () => {
  assert.equal(hourlyRate('0'), 0)
  assert.equal(hourlyRate(' .0001 '), .0001)
  assert.equal(hourlyRate('10000.00'), 10000)
  for (const text of ['', ' ', '.', '1e2', 'NaN', 'Infinity', '10000.01', '-1', '0.00001', '1,000'])
    assert.equal(hourlyRate(text), null)
})

test('target gross margin uses revenue as the denominator and rounds up only when needed', () => {
  assert.equal(suggestedRate('.30', '25'), .40)
  assert.equal(suggestedRate('.3001', '25'), .41)
  assert.equal(suggestedRate('.07', '0'), .07)
  assert.equal(suggestedRate('.0001', '0'), .01)
  assert.equal(suggestedRate('.3333', '33.34'), .5)
  assert.equal(suggestedRate('1', '99.99'), 10000)
})

test('both operator inputs are required and the result must be a valid hourly rate', () => {
  for (const pair of [['', '20'], ['1', ''], ['0', '30'], ['-1', '0'], ['1.01', '99.99'],
    ['1', '100'], ['1', '-1'], ['1', '3.555'], ['1', 'NaN'], ['10000', '10']])
    assert.equal(suggestedRate(...pair), null)
})
