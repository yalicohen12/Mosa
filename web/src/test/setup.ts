import { vi } from 'vitest'

// useEChart imports ECharts lazily. In tests that import can resolve after a file's jsdom
// environment is torn down, and ECharts touches `document` at module load, which fails the run
// ("document is not defined") on slower machines such as CI. Charts are not asserted in jsdom,
// so a stub instance is enough.
vi.mock('../echartsSetup', () => ({
  echarts: {
    init: () => ({ on() {}, setOption() {}, resize() {}, dispose() {} }),
  },
}))
