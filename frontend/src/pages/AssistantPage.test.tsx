import { expect, it } from 'vitest'

import { modeOf } from './AssistantPage'

it('labels each generation mode and never treats replay or a missing provider as live', () => {
  expect(modeOf({ status: 'ok', catalog: true, generation: 'offline' })).toMatchObject({ live: false, label: 'Replay' })
  expect(modeOf({ status: 'ok', catalog: true })).toMatchObject({ live: false, label: 'Replay' })
  expect(modeOf({ status: 'ok', catalog: true, generation: 'live', provider: 'groq', model: 'openai/gpt-oss-20b' }))
    .toMatchObject({ live: true, label: 'Groq Live' })
  expect(modeOf({ status: 'ok', catalog: true, generation: 'live', provider: 'ollama', model: 'qwen3:4b-instruct' }))
    .toMatchObject({ live: true, label: 'Ollama Local' })
})
