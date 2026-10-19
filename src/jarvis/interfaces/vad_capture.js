/* Proven Silero/FrameProcessor via the pinned vad-web package; no energy VAD. */
class JarvisVADCapture {
  static initialization = Promise.resolve();
  constructor() { this.closed = false; this.enabled = false; this.queue = Promise.resolve(); this.queued = 0; this.sessions = new Set(); }
  async initialize() {
    if (!globalThis.vad?.AudioNodeVAD || !globalThis.ort) throw Error('vad_unavailable');
    this.context = new AudioContext(); await this.context.resume();
    if (this.closed) { await this.close(); throw Error('cancelled'); }
    const previous = JarvisVADCapture.initialization; let release;
    JarvisVADCapture.initialization = new Promise(resolve => { release = resolve; });
    await previous;
    if (this.closed) { release(); throw Error('cancelled'); }
    // vad-web destroys audio nodes but does not expose its ORT session. Track
    // documented create/release calls during serialized model initialization.
    const create = ort.InferenceSession.create;
    const tracked = async (...args) => { const session = await create.apply(ort.InferenceSession, args); if (this.closed) { await session.release(); throw Error('cancelled'); } this.sessions.add(session); return session; };
    ort.InferenceSession.create = tracked;
    try { this.node = await vad.AudioNodeVAD.new(this.context, {
      model: 'v5', baseAssetPath: '/vad/', onnxWASMBasePath: '/vad/',
      positiveSpeechThreshold: .7, negativeSpeechThreshold: .35,
      redemptionMs: 1400, preSpeechPadMs: 800, minSpeechMs: 160,
      submitUserSpeechOnPause: false,
      ortConfig: runtime => { runtime.env.wasm.numThreads = 1; runtime.env.wasm.proxy = false; runtime.env.logLevel = 'error'; },
      onSpeechStart: () => {},
      onSpeechRealStart: () => { if (this.enabled) this.hooks.start(); },
      onSpeechEnd: audio => { if (this.enabled) this.hooks.end(audio, {hangover_ms: 1400, preroll_ms: 800, last_voice_frame_ms: this.lastVoice ?? null}); },
      onVADMisfire: () => {},
      onFrameProcessed: probabilities => { if (this.enabled && probabilities.isSpeech >= .7) this.lastVoice = performance.now(); }
    }); } finally { if (ort.InferenceSession.create === tracked) ort.InferenceSession.create = create; release(); }
    const process = this.node.processFrame.bind(this.node);
    // RNN frames must be sequential; reject overload instead of dropping syllables.
    this.node.processFrame = frame => {
      if (!this.enabled || this.closed) return Promise.resolve();
      if (++this.queued > 12) { this.queued--; this.hooks.error(Error('vad_overload')); return Promise.resolve(); }
      this.queue = this.queue.then(() => this.enabled && !this.closed ? process(frame) : undefined)
        .catch(() => { if (this.enabled) this.hooks.error(Error('vad_failed')); }).finally(() => { this.queued--; });
      return this.queue;
    };
    if (this.closed) { await this.close(); throw Error('cancelled'); }
    return this;
  }
  async listen(hooks) {
    this.hooks = hooks;
    if (this.closed) throw Error('cancelled');
    const stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}, video: false});
    if (this.closed) { stream.getTracks().forEach(track => track.stop()); return; }
    this.stream = stream;
    for (const track of stream.getTracks()) track.onended = () => { if (this.enabled) hooks.error(Error('microphone_revoked')); };
    this.input = this.context.createMediaStreamSource(stream); this.enabled = true;
    await this.node.receive(this.input);
    if(this.closed||!this.enabled)return;
    await this.node.start();
    if(this.closed||!this.enabled){await this.pause();return}
    window.jarvisMicrophoneActive = true;
  }
  async pause() {
    this.enabled = false; window.jarvisMicrophoneActive = false;
    this.stream?.getTracks().forEach(track => { track.onended = null; track.stop(); }); this.stream = null;
    this.input?.disconnect(); this.input = null; this.node?.pause();
    let timer;
    try { await Promise.race([this.queue, new Promise((_, reject) => { timer = setTimeout(() => reject(Error('vad_drain_timeout')), 2000); })]); }
    finally { clearTimeout(timer); }
  }
  async close() {
    if(this.closing)return this.closing;
    this.closed = true;
    return this.closing=(async()=>{
    try { await this.pause(); }
    finally {
      this.node?.destroy(); this.node = null;
      if (this.context && this.context.state !== 'closed') await this.context.close();
      this.context = null;
      for (const session of this.sessions) await session.release();
      this.sessions.clear();
    }
    })();
  }
}
function jarvisPCM16(audio) {
  const bytes = new Uint8Array(44 + audio.length * 2), view = new DataView(bytes.buffer);
  const text = (at, value) => { for (let n = 0; n < value.length; n++) view.setUint8(at+n,value.charCodeAt(n)); };
  text(0,'RIFF'); view.setUint32(4,36+audio.length*2,true); text(8,'WAVE'); text(12,'fmt ');
  view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
  view.setUint32(24,16000,true); view.setUint32(28,32000,true); view.setUint16(32,2,true); view.setUint16(34,16,true);
  text(36,'data'); view.setUint32(40,audio.length*2,true);
  for (let n=0;n<audio.length;n++) { const value=Math.max(-1,Math.min(1,audio[n])); view.setInt16(44+n*2,value<0?value*32768:value*32767,true); }
  return bytes;
}
