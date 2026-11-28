import type { SpringConfig } from './tokens'

export interface SpringState { x: number; v: number }

/** One semi-implicit Euler step (mass 1); stable at 1/60 s for the token stiffnesses when sub-stepped. */
export function step(s: SpringState, target: number, cfg: SpringConfig, dt: number): SpringState {
  const k = (2 * Math.PI / cfg.response) ** 2
  const c = (4 * Math.PI * cfg.damping) / cfg.response
  const v = s.v + (-k * (s.x - target) - c * s.v) * dt
  return { x: s.x + v * dt, v }
}

export const atRest = (s: SpringState, target: number, eps: number) => Math.abs(s.x - target) < eps && Math.abs(s.v) < eps * 10
