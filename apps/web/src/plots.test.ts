import { describe, expect, it } from 'vitest'
import { confusionCounts, ema, rollingAccuracy, trainingSeries } from './plots'

describe('journaux du Trainer', () => {
  it.each([[], null, undefined])('accepte les journaux absents ou vides', (logs) => {
    expect(trainingSeries(logs)).toEqual({
      steps: [],
      loss: [],
      evalSteps: [],
      evalLoss: [],
      lr: [],
      grad: [],
      epochBoundaries: [],
    })
  })
  it('aligne les mesures sur leurs vrais pas et ne double pas la validation finale', () => {
    expect(
      trainingSeries([
        { step: 2, loss: 0.5, grad_norm: 1, epoch: 1.04 },
        { step: 1, loss: 1, learning_rate: 0, epoch: 0.5 },
        { step: 2, eval_loss: 2 },
        { step: 2, eval_loss: 1.5 },
        { step: 3, train_loss: 0.75 },
        { loss: 3 },
        null,
      ]),
    ).toEqual({
      steps: [1, 2],
      loss: [1, 0.5],
      lr: [0, null],
      grad: [null, 1],
      evalSteps: [2],
      evalLoss: [1.5],
      epochBoundaries: [2],
    })
  })
  it('initialise la moyenne avec la première perte et conserve les lacunes', () => {
    expect(ema([])).toEqual([])
    expect(ema([10, null, 0])).toEqual([10, null, 9])
    expect(ema([null, 4, 0, 2], 0.5)).toEqual([null, 4, 2, 2])
  })
})

const days = [
  {
    observed: 'up',
    fixed: {
      original: { checks: { direction: 'up' } },
      specialized: { checks: { direction: 'flat' } },
    },
  },
  { observed: 'flat', fixed: { original: { checks: { direction: 'down' } } } },
  { observed: 'down' },
]
describe('directions à entrées fixes', () => {
  it('compte chaque séance dans la ligne observée et distingue les abstentions', () => {
    expect(confusionCounts([], 'original')).toEqual(Array.from({ length: 3 }, () => [0, 0, 0, 0]))
    expect(confusionCounts(days, 'original')).toEqual([
      [1, 0, 0, 0],
      [0, 0, 0, 1],
      [0, 1, 0, 0],
    ])
    expect(confusionCounts(days, 'specialized')).toEqual([
      [0, 0, 1, 0],
      [0, 0, 0, 1],
      [0, 0, 0, 1],
    ])
  })
  it('attend une fenêtre complète et ne divise que par le nombre de prédictions', () => {
    expect(rollingAccuracy([], 'original')).toEqual([])
    expect(rollingAccuracy(days, 'original', 2)).toEqual([null, 0.5, 0])
    expect(rollingAccuracy(days, 'specialized', 2)).toEqual([null, 0, null])
    expect(rollingAccuracy(Array(20).fill(days[0]), 'original')).toEqual([
      ...Array(19).fill(null),
      1,
    ])
  })
})
