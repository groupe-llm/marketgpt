import { afterEach, describe, expect, it, vi } from 'vitest'
import { chatStream, type ChatStep } from './api'

/** A streamed response whose body arrives in the given raw chunks. */
function streamed(chunks: string[], status = 200): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  return new Response(body, { status })
}

function serve(response: Response) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
}

afterEach(() => vi.unstubAllGlobals())

describe('chatStream', () => {
  it('reassembles events split across chunks', async () => {
    const reply = { kind: 'message', text: 'Bonjour' }
    const lines = [
      JSON.stringify({ type: 'step', step: 'market' }),
      JSON.stringify({ type: 'step', step: 'news' }),
      JSON.stringify({ type: 'reply', reply }),
    ].join('\n')
    serve(streamed([lines.slice(0, 7), lines.slice(7, 40), lines.slice(40) + '\n']))
    const steps: ChatStep[] = []
    await expect(chatStream('q', (s) => steps.push(s))).resolves.toEqual(reply)
    expect(steps).toEqual(['market', 'news'])
  })

  it('raises error events with their detail', async () => {
    serve(
      streamed([JSON.stringify({ type: 'error', status: 503, detail: 'Ollama absent' }) + '\n']),
    )
    await expect(chatStream('q', () => {})).rejects.toThrow('Ollama absent')
  })

  it('reports a stream that ends without a reply', async () => {
    serve(streamed([JSON.stringify({ type: 'step', step: 'model' }) + '\n']))
    await expect(chatStream('q', () => {})).rejects.toThrow('interrompue')
  })

  it('surfaces API error details before streaming', async () => {
    serve(new Response(JSON.stringify({ detail: 'Question vide' }), { status: 422 }))
    await expect(chatStream('', () => {})).rejects.toThrow('Question vide')
  })

  it('explains an unreachable backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('fetch failed')))
    await expect(chatStream('q', () => {})).rejects.toThrow('API injoignable')
  })
})
