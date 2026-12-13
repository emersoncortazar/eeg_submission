import type { Machine, Status } from './types.ts'

/** Only the server can say that this Desk is open. A failed status request cannot. */
export function deskAccess(status: Pick<Status, 'desk_locked'> | null, signedIn: boolean) {
  if (status?.desk_locked === false) return 'open'
  if (status?.desk_locked !== true) return 'pending'
  return signedIn ? 'signedIn' : 'locked'
}

/** Count rates separately from model tests. An explicit zero is a rate. */
export function laptopSetup(machines: Machine[]) {
  const online = machines.filter(m => m.up && m.via !== 'import')
  return {
    total: online.length,
    priced: online.filter(m => m.operator_price_per_hour != null).length,
    testing: online.some(m => m.running === 'testing' || m.running === 'loading'),
    agent: online.some(m => m.via !== 'browser'),
    browser: online.some(m => m.via === 'browser'),
  }
}
