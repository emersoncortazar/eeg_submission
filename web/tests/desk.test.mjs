import assert from 'node:assert/strict'
import test from 'node:test'
import { deskAccess, laptopSetup } from '../src/desk.ts'
import { tabValue } from '../src/tabValue.ts'

test('the status response determines whether the Desk asks for a passcode', () => {
  assert.equal(deskAccess(null, false), 'pending')
  assert.equal(deskAccess({}, true), 'pending')
  assert.equal(deskAccess({desk_locked: false}, false), 'open')
  assert.equal(deskAccess({desk_locked: false}, true), 'open')
  assert.equal(deskAccess({desk_locked: true, open_view: true, open_rent: true}, false), 'locked')
  assert.equal(deskAccess({desk_locked: true}, true), 'signedIn')
})

test('count connected laptop rates independently from tests and include a deliberate zero', () => {
  const agent = { via: 'agent', up: true, operator_price_per_hour: null, measurements: 2 }
  assert.deepEqual(laptopSetup([
    agent, { ...agent, via: 'browser', running: 'testing', operator_price_per_hour: 0 },
    { ...agent, operator_price_per_hour: 0.1 }, { ...agent, via: 'import' }, { ...agent, up: false },
  ]), { total: 3, priced: 2, agent: true, browser: true, testing: true })
  assert.deepEqual(laptopSetup([]), { total: 0, priced: 0, agent: false, browser: false, testing: false })
})

test('blocked tab storage does not break access, a rental or signing out', () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage')
  try {
    Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, get() { throw Error('Blocked') } })
    const desk = tabValue('desk'), rental = tabValue('rental')
    assert.equal(desk.read(), null)
    desk.write('one')
    rental.write('two')
    assert.equal(desk.read(), 'one')
    desk.write(null)
    assert.equal(desk.read(), null)
    assert.equal(rental.read(), 'two')
    assert.equal(tabValue('desk').read(), null)
  } finally {
    if (original) Object.defineProperty(globalThis, 'sessionStorage', original)
    else delete globalThis.sessionStorage
  }
})
