// The training task on the laptop's graphics chip, through WebGPU. Real training, written in this file:
// one hidden layer of 256, learning y = sin(3x) from 1,024 fresh examples a step, by plain gradient descent.
// The same idea as train.ts but a larger network, so its steps a second compare only with other GPU runs.
// The server only says for how long. Nothing it sends is run.
import { breathe } from './awake'
import { TRAIN_MAX_SECONDS } from './train'
import type { TrainProgress, TrainResult } from './train'

const H = 256, B = 1024, STEPS_AT_ONCE = 20
const SHADER = `
const H = ${H}u; const B = ${B}u; const LR = 0.05;
@group(0) @binding(0) var<storage, read_write> w: array<f32>;        // w1 (H), b1 (H), w2 (H), b2
@group(0) @binding(1) var<storage, read_write> hid: array<f32>;      // B rows of H
@group(0) @binding(2) var<storage, read_write> ex: array<vec2f>;     // for each example: x, error
@group(0) @binding(3) var<storage, read_write> step: array<u32>;
fn rand(n: u32) -> f32 {
  var v = n * 747796405u + 2891336453u;
  v = ((v >> ((v >> 28u) + 4u)) ^ v) * 277803737u;
  return f32((v >> 22u) ^ v) / 4294967296.0;
}
@compute @workgroup_size(64) fn forward(@builtin(global_invocation_id) id: vec3u) {
  let b = id.x;
  let x = rand(step[0] * B + b) * 2.0 - 1.0;
  var y = w[3u * H];
  for (var i = 0u; i < H; i++) {
    let h = tanh(w[i] * x + w[H + i]);
    hid[b * H + i] = h;
    y += w[2u * H + i] * h;
  }
  ex[b] = vec2f(x, y - sin(3.0 * x));
}
@compute @workgroup_size(64) fn learn(@builtin(global_invocation_id) id: vec3u) {
  let i = id.x;
  if (i == H) {                        // one extra worker for the last bias and the step count
    var g = 0.0;
    for (var b = 0u; b < B; b++) { g += ex[b].y; }
    w[3u * H] -= LR * g / f32(B);
    step[0] += 1u;
    return;
  }
  if (i > H) { return; }
  let v = w[2u * H + i];
  var g1 = 0.0; var gb = 0.0; var g2 = 0.0;
  for (var b = 0u; b < B; b++) {
    let h = hid[b * H + i]; let e = ex[b];
    let d = e.y * v * (1.0 - h * h);
    g2 += e.y * h; g1 += d * e.x; gb += d;
  }
  w[i] -= LR * g1 / f32(B); w[H + i] -= LR * gb / f32(B); w[2u * H + i] = v - LR * g2 / f32(B);
}`

// The few parts of WebGPU used here; the TypeScript version in this project does not ship its types.
/* eslint-disable @typescript-eslint/no-explicit-any */
const STORAGE = 0x80, COPY_SRC = 0x4, COPY_DST = 0x8, MAP_READ = 0x1

/** Null when this browser cannot use the graphics chip; the caller then trains on the processor and says so. */
export async function trainOnGpu(seconds: number, shouldStop: () => boolean, onProgress?: (p: TrainProgress) => void): Promise<TrainResult | null> {
  const adapter = await (navigator as any).gpu?.requestAdapter().catch(() => null)
  if (!adapter) return null
  const device: any = await adapter.requestDevice().catch(() => null)
  if (!device) return null
  try {
    let lost = false
    void device.lost.then(() => { lost = true })
    device.pushErrorScope('validation')
    const buffer = (size: number, usage: number) => device.createBuffer({ size, usage })
    const w = buffer((3 * H + 1) * 4, STORAGE | COPY_DST), hid = buffer(B * H * 4, STORAGE)
    const ex = buffer(B * 8, STORAGE | COPY_SRC), step = buffer(4, STORAGE | COPY_DST), out = buffer(B * 8, MAP_READ | COPY_DST)
    let seed = 12345                                 // a small fixed generator, so every run starts the same
    const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296 }
    const start0 = new Float32Array(3 * H + 1)
    for (let i = 0; i < H; i++) { start0[i] = rand() * 4 - 2; start0[H + i] = rand() * 2 - 1; start0[2 * H + i] = (rand() - 0.5) / 16 }
    device.queue.writeBuffer(w, 0, start0)
    const module = device.createShaderModule({ code: SHADER })
    const entry = (binding: number) => ({ binding, visibility: 4, buffer: { type: 'storage' } })
    const layout = device.createBindGroupLayout({ entries: [0, 1, 2, 3].map(entry) })
    const pipe = (entryPoint: string) => device.createComputePipeline({
      layout: device.createPipelineLayout({ bindGroupLayouts: [layout] }), compute: { module, entryPoint } })
    const forward = pipe('forward'), learn = pipe('learn')
    const group = device.createBindGroup({ layout, entries: [w, hid, ex, step].map((b, binding) => ({ binding, resource: { buffer: b } })) })
    if (await device.popErrorScope()) return null

    /** Runs some steps and waits for the chip to finish them. Returns the error of the last step. */
    const go = async (n: number) => {
      const enc = device.createCommandEncoder(), pass = enc.beginComputePass()
      pass.setBindGroup(0, group)
      for (let s = 0; s < n; s++) {
        pass.setPipeline(forward); pass.dispatchWorkgroups(B / 64)
        pass.setPipeline(learn); pass.dispatchWorkgroups(H / 64 + 1)
      }
      pass.end()
      enc.copyBufferToBuffer(ex, 0, out, 0, B * 8)
      device.queue.submit([enc.finish()])
      await out.mapAsync(1)
      const e = new Float32Array(out.getMappedRange())
      let sum = 0
      for (let b = 0; b < B; b++) sum += e[2 * b + 1] ** 2
      out.unmap()
      return sum / B
    }
    const first = await go(1)
    const start = performance.now(), total = Math.min(seconds, TRAIN_MAX_SECONDS), end = start + total * 1000
    let steps = 0, last = first, lastTold = start, toldSteps = 0
    while (performance.now() < end && !shouldStop()) {
      last = await go(STEPS_AT_ONCE)
      if (lost || !Number.isFinite(last)) throw new Error('The graphics chip stopped.')
      steps += STEPS_AT_ONCE
      const now = performance.now()
      if (onProgress && now - lastTold > 1000) {
        onProgress({ steps_per_s: Math.round((steps - toldSteps) / ((now - lastTold) / 1000)), seconds_done: +((now - start) / 1000).toFixed(1),
          seconds_total: total, error: +last.toFixed(5) })
        lastTold = now; toldSteps = steps
      }
      await breathe()
    }
    const took = Math.max((performance.now() - start) / 1000, 1e-9)
    return { steps, seconds: +took.toFixed(1), steps_per_s: +(steps / took).toFixed(1), loss_start: +first.toFixed(4), loss_end: +last.toFixed(5) }
  } finally { device.destroy() }
}
