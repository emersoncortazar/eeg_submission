// The training task for a laptop that joined from a browser. The same task as train_task in tools/agent.py:
// a very small network learning y = sin(3x) by plain gradient descent, on the processor.
// The server only says for how long. Nothing it sends is run.
import { breathe } from './awake'

export type TrainResult = { steps: number; seconds: number; steps_per_s: number; loss_start: number; loss_end: number }
export type TrainProgress = { steps_per_s: number; seconds_done: number; seconds_total: number; error: number }
export const TRAIN_MAX_SECONDS = 300

export async function trainTask(seconds: number, shouldStop: () => boolean, onProgress?: (p: TrainProgress) => void): Promise<TrainResult> {
  const H = 16, B = 16, LR = 0.05
  let seed = 12345                                   // a small fixed generator, so every run starts the same
  const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296 }
  const w1 = Float64Array.from({ length: H }, () => rand() * 2 - 1), b1 = new Float64Array(H)
  const w2 = Float64Array.from({ length: H }, () => rand() - 0.5)
  let b2 = 0
  const h = new Float64Array(H), gw1 = new Float64Array(H), gb1 = new Float64Array(H), gw2 = new Float64Array(H)
  const losses: number[] = []
  const start = performance.now(), end = start + Math.min(seconds, TRAIN_MAX_SECONDS) * 1000
  let steps = 0, lastTold = start, toldSteps = 0
  while (performance.now() < end && !shouldStop()) {
    const slice = performance.now() + 40             // work in short slices so the page and its heartbeat keep going
    while (performance.now() < slice) {
      gw1.fill(0); gb1.fill(0); gw2.fill(0)
      let gb2 = 0, loss = 0
      for (let n = 0; n < B; n++) {
        const x = rand() * 2 - 1
        let out = b2
        for (let i = 0; i < H; i++) { h[i] = Math.tanh(w1[i] * x + b1[i]); out += w2[i] * h[i] }
        const err = out - Math.sin(3 * x)
        loss += err * err; gb2 += err
        for (let i = 0; i < H; i++) {
          gw2[i] += err * h[i]
          const d = err * w2[i] * (1 - h[i] * h[i])
          gw1[i] += d * x; gb1[i] += d
        }
      }
      for (let i = 0; i < H; i++) { w1[i] -= LR * gw1[i] / B; b1[i] -= LR * gb1[i] / B; w2[i] -= LR * gw2[i] / B }
      b2 -= LR * gb2 / B
      steps++
      if (steps % 50 === 0) losses.push(loss / B)
    }
    const now = performance.now()
    if (onProgress && now - lastTold > 1000) {     // the speed over the last second, so a slowdown shows at once
      const last = losses.slice(-20)
      onProgress({ steps_per_s: Math.round((steps - toldSteps) / ((now - lastTold) / 1000)), seconds_done: +((now - start) / 1000).toFixed(1),
        seconds_total: seconds, error: +(last.reduce((s, v) => s + v, 0) / Math.max(1, last.length)).toFixed(4) })
      lastTold = now; toldSteps = steps
    }
    await breathe()
  }
  const took = Math.max((performance.now() - start) / 1000, 1e-9)
  const n = Math.max(1, Math.min(50, Math.floor(losses.length / 4)))
  const mean = (a: number[]) => a.reduce((s, v) => s + v, 0) / Math.max(1, a.length)
  return { steps, seconds: +took.toFixed(1), steps_per_s: +(steps / took).toFixed(1),
    loss_start: +mean(losses.slice(0, n)).toFixed(4), loss_end: +mean(losses.slice(-n)).toFixed(4) }
}
