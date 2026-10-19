/* Half-duplex lifecycle. No transcript is submitted until VAD ends a full turn. */
class JarvisVoiceCycle {
  constructor(ports, limits = {}) {
    this.ports = ports;
    this.limits = {idle: 20000, speech: 29200, session: 600000, turns: 20, ...limits};
    this.state = 'ready'; this.epoch = 0; this.active = false; this.capture = null;
    this.timers = new Set(); this.turn = 0; this.sequence = 0;
  }
  stateTo(value, detail = {}) { this.state = value; this.ports.state(value, detail); }
  later(callback, ms) { const id = setTimeout(() => { this.timers.delete(id); callback(); }, ms); this.timers.add(id); return id; }
  clear() { for (const id of this.timers) clearTimeout(id); this.timers.clear(); }
  current(epoch, conversation) { return this.active && epoch === this.epoch && conversation === this.conversation; }
  async start(conversation) {
    await this.stop();
    this.active = true; this.conversation = conversation; this.turn = 0;
    this.started = performance.now(); const epoch = ++this.epoch;
    this.sessionTimer = setTimeout(() => this.pause('session_limit'), this.limits.session);
    this.stateTo('ready');
    try {
      const capture = this.ports.capture(); this.capture = capture;
      await capture.initialize?.();
      if (!this.current(epoch, conversation)) { await capture.close(); return; }
      this.capture = capture; await this.listen();
    } catch (error) { if (this.current(epoch, conversation)) await this.fail(error); }
  }
  async listen() {
    if (!this.active) return;
    if (performance.now() - this.started >= this.limits.session || this.turn >= this.limits.turns) {
      await this.pause('session_limit'); return;
    }
    this.clear(); const epoch = this.epoch, conversation = this.conversation, sequence = ++this.sequence;
    this.stateTo('listening'); let speaking = false;
    this.later(() => this.pause('silence_limit'), this.limits.idle);
    this.later(() => this.pause('session_limit'), this.limits.session - (performance.now() - this.started));
    try {
      await this.capture.listen({
        start: () => {
          if (!this.current(epoch, conversation) || sequence !== this.sequence || this.state !== 'listening' || speaking) return;
          speaking = true; this.clear();
          this.later(() => this.fail(new Error('audio_limit')), Math.min(this.limits.speech, this.limits.session - (performance.now() - this.started)));
          this.stateTo('listening', {speech: true});
        },
        end: (audio, metrics) => {
          if (!this.current(epoch, conversation) || sequence !== this.sequence || this.state !== 'listening') return;
          // Changing state synchronously makes duplicate end events harmless.
          this.clear(); this.stateTo('transcribing');
          this.resolve(audio, metrics, epoch, conversation);
        },
        error: error => { if (this.current(epoch, conversation)) this.fail(error); }
      });
      if (!this.current(epoch, conversation)) await this.capture?.pause();
    } catch (error) { if (this.current(epoch, conversation)) await this.fail(error); }
  }
  async resolve(audio, vad, epoch, conversation) {
    const key = this.ports.identifier(), ended = performance.now();
    try {
      await this.capture.pause();
      if (!(audio instanceof Float32Array) || audio.length < 6400 || audio.length > 480000) throw Error('audio_limit');
      if (!this.current(epoch, conversation)) return;
      const sttStart = performance.now();
      const transcript = await this.ports.transcribe(audio, key, conversation);
      if (!this.current(epoch, conversation)) return;
      const sttMs = performance.now() - sttStart;
      if (typeof transcript.text !== 'string' || !transcript.text.trim()) throw Error('no_speech');
      this.ports.transcript(transcript.text.normalize('NFC'));
      this.stateTo('responding'); const generationStart = performance.now();
      const response = await this.ports.submit(transcript.text.normalize('NFC'), key, conversation);
      if (!this.current(epoch, conversation)) return;
      const generationMs = performance.now() - generationStart;
      if (!response || response.finish_reason !== 'stop') throw Error('response_incomplete');
      this.stateTo('speaking');
      const speech = await this.ports.speak(response.item);
      if (!this.current(epoch, conversation)) return;
      this.ports.metrics({utterance_id: key, audio_seconds:audio.length/16000,
        vad: {...vad, end_delay_ms:vad?.last_voice_frame_ms==null?null:ended-vad.last_voice_frame_ms, end_event: 'VAD estimate, not human ground truth'},
        stt_client_ms: sttMs, stt_server_seconds: transcript.transcription_seconds,
        generation_ms: generationMs, generation_first_content_ms: response.first_content_ms,
        first_audio_after_tts_request_ms: speech?.audio_start_ms ?? null,
        first_audio_after_vad_end_ms: speech?.audio_start_ms == null ? null : sttMs + generationMs + speech.audio_start_ms,
        cycle_ms: performance.now() - ended, outcome: speech?.outcome});
      if (speech?.outcome !== 'ended') throw Error(speech?.outcome || 'audio_failed');
      this.turn++; await this.listen();
    } catch (error) { if (this.current(epoch, conversation)) await this.fail(error); }
  }
  async interrupt() {
    if (!this.active) return;
    const conversation = this.conversation;
    await this.pause('interrupted');
    await this.start(conversation);
  }
  async pause(reason = 'paused') {
    this.active = false; ++this.epoch; ++this.sequence; this.clear(); clearTimeout(this.sessionTimer);
    this.stateTo('paused', {reason}); this.ports.cancel(reason);
    const capture = this.capture; this.capture = null;
    if (capture) {
      try { await capture.close(); }
      catch (error) { this.stateTo('error', {reason: error.message || 'capture_cleanup_failed'}); return false; }
    }
    return true;
  }
  async fail(error) { await this.pause('error'); this.stateTo('error', {reason: error.message || 'voice_error'}); }
  async stop(reason = 'stopped') { if (await this.pause(reason)) this.stateTo('ready'); }
}
if (typeof module !== 'undefined') module.exports = {JarvisVoiceCycle};
else globalThis.JarvisVoiceCycle = JarvisVoiceCycle;
