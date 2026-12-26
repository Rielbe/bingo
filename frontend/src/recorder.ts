/** Must match SAMPLE_RATE in backend/bingo/recordings.py. */
const SAMPLE_RATE = 22050

/** Browsers only expose the microphone on localhost or over HTTPS. */
export const canRecord = Boolean(navigator.mediaDevices?.getUserMedia)

export async function openMicrophone(): Promise<MediaStream> {
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } })
  } catch (e) {
    const denied = (e as DOMException).name === 'NotAllowedError'
    throw new Error(
      denied
        ? 'El navegador no tiene permiso para usar el micrófono.'
        : 'No se ha encontrado ningún micrófono.',
    )
  }
}

export interface Take {
  /** Stops recording and returns the audio as WAV. */
  finish: () => Promise<Blob>
  discard: () => void
}

/** Starts a take; resolves once the microphone is actually being recorded. */
export function startTake(stream: MediaStream): Promise<Take> {
  return new Promise((resolve, reject) => {
    const recorder = new MediaRecorder(stream)
    const chunks: Blob[] = []
    recorder.ondataavailable = (e) => chunks.push(e.data)
    recorder.onerror = () => reject(new Error('No se ha podido grabar.'))
    const stop = () =>
      new Promise<void>((done) => {
        if (recorder.state === 'inactive') return done()
        recorder.onstop = () => done()
        recorder.stop()
      })
    recorder.onstart = () =>
      resolve({
        async finish() {
          await stop()
          return toWav(new Blob(chunks))
        },
        discard: () => void stop(),
      })
    recorder.start()
  })
}

/** Each browser records in its own format; the server always gets WAV. */
async function toWav(recorded: Blob): Promise<Blob> {
  // Decoding in a context with this rate also resamples.
  const context = new OfflineAudioContext(1, 1, SAMPLE_RATE)
  const samples = (await context.decodeAudioData(await recorded.arrayBuffer())).getChannelData(0)
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (at: number, value: string) =>
    [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, SAMPLE_RATE, true)
  view.setUint32(28, SAMPLE_RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true))
  return new Blob([view], { type: 'audio/wav' })
}
