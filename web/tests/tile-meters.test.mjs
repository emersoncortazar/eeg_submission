import assert from 'node:assert/strict'
import test from 'node:test'
import { pickMeters } from '../src/tileMeters.ts'

test('an idle GPU machine shows GPU and GPU memory', () => {
  assert.deepEqual(pickMeters({ gpu: 0, gpuMemory: 0, processor: 0, memory: 0 }), ['gpu', 'gpuMemory'])
})

test('a machine busy on its processor shows processor and memory', () => {
  assert.deepEqual(pickMeters({ gpu: 0, gpuMemory: 0, processor: 4, memory: 23 }), ['processor', 'memory'])
})

test('the two busiest are shown in a fixed order', () => {
  assert.deepEqual(pickMeters({ gpu: 80, gpuMemory: 10, processor: 5, memory: 60 }), ['gpu', 'memory'])
})

test('a machine with no GPU readings shows what it has', () => {
  assert.deepEqual(pickMeters({ processor: 12, memory: 40 }), ['processor', 'memory'])
  assert.deepEqual(pickMeters({ memory: 40 }), ['memory'])
})

test('small changes do not swap the bars', () => {
  const before = ['processor', 'memory']
  assert.deepEqual(pickMeters({ gpu: 6, gpuMemory: 0, processor: 4, memory: 23 }, before), before)
  assert.deepEqual(pickMeters({ gpu: 30, gpuMemory: 0, processor: 4, memory: 23 }, before), ['gpu', 'memory'])
})

test('a bar that stops reporting is replaced', () => {
  assert.deepEqual(pickMeters({ gpu: 0, gpuMemory: 0, memory: 23 }, ['processor', 'memory']), ['gpu', 'memory'])
})
