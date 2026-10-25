/* Half-duplex lifecycle. No transcript is submitted until VAD ends a full turn. */
function responseFailure(response) {
  if (response?.finish_reason === 'stop') return null;
  const terminal=response?.finish_reason, reason=response?.resolution_reason||response?.code;
  const origin=terminal==='timeout'?'coordinator':
    ['engines_unavailable','no_search_content'].includes(reason)?'search':'coordinator';
  const code=terminal==='timeout'?'coordinator_timeout':terminal==='cancelled'?'response_cancelled':
    origin==='search'?'search_failed':reason==='source_requirement_unmet'?'evidence_missing':'response_incomplete';
  return {origin,code,phase:response?.failure_phase||'resolution',finish_reason:terminal||'unknown',reason:reason||null};
}
class JarvisVoiceCycle {
  constructor(ports, limits = {}) {
    this.ports = ports;
    this.limits = {idle: 0, speech: 29200, session: 600000, turns: 20, ...limits};
    this.state = 'ready'; this.epoch = 0; this.active = false; this.capture = null;
    this.timers = new Set(); this.turn = 0; this.sequence = 0;
  }
  stateTo(value, detail = {}) { this.state = value;this.trace=[...(this.trace||[]),{state:value,at:performance.now(),...detail}].slice(-64);this.ports.state(value, detail); }
  later(callback, ms) { const id = setTimeout(() => { this.timers.delete(id); callback(); }, ms); this.timers.add(id); return id; }
  clear() { for (const id of this.timers) clearTimeout(id); this.timers.clear(); }
  current(epoch, conversation) { return this.active && epoch === this.epoch && conversation === this.conversation; }
  async start(conversation) {
    await this.stop();
    this.active = true; this.conversation = conversation; this.turn = 0;
    this.started = performance.now(); const epoch = ++this.epoch;
    this.sessionTimer = setTimeout(() => this.pause('session_limit'), this.limits.session);
    this.stateTo('initializing', {phase:'vad'});
    try {
      const capture = this.ports.capture(); this.capture = capture;
      const initializing=performance.now();await capture.initialize?.();this.initializationMs=performance.now()-initializing;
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
    this.trace=[];this.stateTo('initializing', {phase:'microphone'});let speaking = false;const opening=performance.now();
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
      else{this.microphoneMs=performance.now()-opening;this.stateTo('listening',{ready:true});if(this.limits.idle>0)this.later(()=>this.pause('silence_limit'),this.limits.idle)}
    } catch (error) { if (this.current(epoch, conversation)) await this.fail(error); }
  }
  async resolve(audio, vad, epoch, conversation) {
    const key = this.ports.identifier(), ended = performance.now();
    const inflight=this.inflight={key,ended,reported:false,conversation,metrics:{},phase:'recognition'};
    try {
      await this.capture.pause();
      if (!(audio instanceof Float32Array) || audio.length < 6400 || audio.length > 480000) throw Error('audio_limit');
      if (!this.current(epoch, conversation)) return;
      const sttStart = performance.now();
      const transcript = await this.ports.transcribe(audio, key, conversation);
      if (!this.current(epoch, conversation)) return;
      const sttMs = performance.now() - sttStart;
      inflight.metrics={stt_client_ms:sttMs,stt_server_seconds:transcript.transcription_seconds,stt_metrics:transcript.metrics||{}};
      if (typeof transcript.text !== 'string' || !transcript.text.trim()) throw Error('no_speech');
      this.ports.transcript(transcript.text.normalize('NFC'));
      inflight.phase='coordinator';this.stateTo('responding'); const generationStart = performance.now();
      let progressive=null,generationComplete=false;
      const response = await this.ports.submit(transcript.text.normalize('NFC'), key, conversation, event=>{
        if(event.type==='start'&&this.ports.progressive&&!progressive&&this.current(epoch,conversation)){
          progressive=this.ports.progressive(conversation,event.assistant_message_id,event.item,()=>{if(this.current(epoch,conversation))this.stateTo('speaking',{generation:!generationComplete})});
        }
      });
      generationComplete=true;
      if (!this.current(epoch, conversation)) return;
      const generationMs = performance.now() - generationStart;
      inflight.metrics={...inflight.metrics,generation_ms:generationMs,response_phases:response?.phases||null};
      const failure=responseFailure(response);
      if(failure)throw Object.assign(Error(failure.code),{failure});
      inflight.phase='tts';
      if(!progressive)this.stateTo('speaking');else if(this.state!=='speaking')this.stateTo('preparing_audio');
      const speech = await (progressive||this.ports.speak(response.item));
      if (!this.current(epoch, conversation)) return;
      inflight.reported=true;this.ports.metrics({utterance_id: key, conversation,audio_seconds:audio.length/16000,
        vad: {...vad, end_delay_ms:vad?.last_voice_frame_ms==null?null:ended-vad.last_voice_frame_ms, end_event: 'VAD estimate, not human ground truth'},
        stt_client_ms: sttMs, stt_server_seconds: transcript.transcription_seconds,
        stt_metrics:transcript.metrics||{},vad_initialization_ms:this.turn===0?this.initializationMs:0,microphone_prepare_ms:this.microphoneMs,
        generation_ms: generationMs, generation_first_content_ms: response.first_content_ms,
        response_phases:response.phases||null,phases:this.trace,progressive:Boolean(progressive),speech:speech?.metrics||null,
        first_audio_after_tts_request_ms: speech?.audio_start_ms ?? null,
        first_audio_after_vad_end_ms: speech?.first_audio_at!=null?speech.first_audio_at-ended:speech?.audio_start_ms==null?null:sttMs+generationMs+speech.audio_start_ms,
        cycle_ms: performance.now() - ended, outcome: speech?.outcome});
      if (speech?.outcome !== 'ended') throw Error(speech?.outcome || 'audio_failed');
      this.turn++; await this.listen();
    } catch (error) { if (this.current(epoch, conversation)){
      error.failure??={origin:inflight.phase,phase:inflight.phase,code:error.message||'voice_error'};
      if(!inflight.reported){inflight.reported=true;this.ports.metrics({utterance_id:key,conversation,...inflight.metrics,
        stt_metrics:inflight.phase==='recognition'?error.metrics||{}:inflight.metrics.stt_metrics,
        outcome:error.message||'voice_error',failure:error.failure,phase:this.state,cycle_ms:performance.now()-ended,phases:this.trace})}
      await this.fail(error)
    } }
  }
  async interrupt() {
    if (!this.active) return;
    const conversation = this.conversation;
    await this.pause('interrupted');
    await this.start(conversation);
  }
  async pause(reason = 'paused') {
    if(this.active&&this.inflight&&!this.inflight.reported){this.inflight.reported=true;this.ports.metrics({utterance_id:this.inflight.key,conversation:this.inflight.conversation,...this.inflight.metrics,outcome:reason,
      failure:{origin:'lifecycle',phase:this.state,code:reason},phase:this.state,cycle_ms:performance.now()-this.inflight.ended,phases:this.trace})}
    this.active = false; ++this.epoch; ++this.sequence; this.clear(); clearTimeout(this.sessionTimer);
    const capture = this.capture; this.capture = null;
    this.stateTo('paused', {reason});
    const previous=this.cleanup||Promise.resolve();
    const cleanup=this.cleanup=previous.then(async()=>{await this.ports.cancel(reason);if(capture)await capture.close()});
    try{await cleanup;return true}catch(error){this.stateTo('error',{reason:error.message||'capture_cleanup_failed'});return false}
    finally{if(this.cleanup===cleanup)this.cleanup=null}
  }
  async fail(error) { await this.pause('error'); this.stateTo('error', {reason: error.message || 'voice_error',failure:error.failure}); }
  async stop(reason = 'stopped') { if (await this.pause(reason)) this.stateTo('ready'); }
}
if (typeof module !== 'undefined') module.exports = {JarvisVoiceCycle,responseFailure};
else globalThis.JarvisVoiceCycle = JarvisVoiceCycle;
