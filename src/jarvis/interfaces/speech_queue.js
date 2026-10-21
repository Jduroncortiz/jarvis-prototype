/* Two audio buffers at most, server-owned sentence identities, one synthesis at a time. */
class JarvisSpeechQueue {
  constructor(ports) {
    this.ports=ports;this.audio=ports.audio;this.queue=[];this.controllers=new Set();this.requests=new Set();this.timers=new Set();
    this.next=0;this.played=0;this.identities=[];this.paused=false;this.cancelled=false;this.started=performance.now();this.metrics={segments:[],first_audio_at:null};
    this.done=new Promise(resolve=>this.resolve=resolve);this.work=this.run();
  }
  wake(){this.waiter?.();}
  wait(ms=100){return new Promise(resolve=>{let timer;const finish=()=>{clearTimeout(timer);this.timers.delete(timer);if(this.waiter===finish)this.waiter=null;resolve()};this.waiter=finish;timer=setTimeout(finish,ms);this.timers.add(timer)})}
  async operation(work, timeout, reason){const controller=new AbortController();this.controllers.add(controller);const timer=setTimeout(()=>controller.abort({code:reason}),timeout);this.timers.add(timer);try{return await work(controller.signal)}catch(error){if(controller.signal.aborted)throw Error(controller.signal.reason?.code||'voice_cancelled');throw error}finally{clearTimeout(timer);this.timers.delete(timer);this.controllers.delete(controller)}}
  accept(state){
    if(!state||typeof state!=='object')throw Error('voice_segment_protocol');
    const ids=state.segments;
    if(state.version!==1||typeof state.terminal!=='boolean'||!Number.isInteger(state.segment_count)||state.segment_count<0||state.segment_count>64||!Array.isArray(ids)||ids.length!==state.segment_count||
       ids.some((s,i)=>!s||s.index!==i||typeof s.id!=='string'||!/^[a-f0-9]{64}$/.test(s.id))||new Set(ids.map(s=>s.id)).size!==ids.length)throw Error('voice_segment_protocol');
    if(ids.length<this.identities.length||this.identities.some((id,i)=>id!==ids[i].id))throw Error('voice_source_changed');
    this.identities=ids.map(s=>s.id);return state;
  }
  async play(item){
    const audio=this.audio;audio.src=item.url;audio.playbackRate=this.ports.speed();audio.preservesPitch=true;
    return new Promise((resolve,reject)=>{
      const cleanup=()=>{audio.removeEventListener('ended',ended);audio.removeEventListener('error',failed);audio.removeEventListener('playing',playing);if(this.cancelPlay===cancel)this.cancelPlay=null;URL.revokeObjectURL(item.url);this.currentUrl=null};
      const ended=()=>{cleanup();this.played++;this.ports.state('Preparando audio local');resolve()},failed=()=>{cleanup();reject(Error('audio_failed'))},cancel=()=>{cleanup();reject(Error('voice_cancelled'))};
      const playing=()=>{const now=performance.now();this.ports.state('Leyendo');item.metric.playing_at=now;if(this.metrics.first_audio_at===null)this.metrics.first_audio_at=now;this.ports.playing?.(now,item.metric)};
      this.cancelPlay=cancel;this.currentUrl=item.url;audio.addEventListener('ended',ended,{once:true});audio.addEventListener('error',failed,{once:true});audio.addEventListener('playing',playing,{once:true});
      audio.play().catch(()=>{cleanup();reject(Error('autoplay_blocked'))});
    });
  }
  async run(){
    let state={segment_count:0,terminal:false},statusAt=-Infinity,retries=0,outcome='ended';
    try{
      while(!this.cancelled){
        if(performance.now()-this.started>360000)throw Error('voice_session_limit');
        if(this.failure)throw this.failure;
        if(!state.terminal&&performance.now()-statusAt>=350){state=this.accept(await this.operation(signal=>this.ports.status(signal),8000,'voice_state_timeout'));statusAt=performance.now()}
        if(this.cancelled)break;
        if(state.segment_count<this.next)throw Error('voice_source_changed');
        if(state.terminal&&state.finish_reason!=='stop')throw Error('response_incomplete');
        if(this.next<state.segment_count&&this.queue.length+(this.playing?1:0)<2){
          const id=this.ports.identifier(),index=this.next,at=performance.now();this.requests.add(id);
          if(!this.playing)this.ports.state('Preparando audio local');
          let result;
          try{result=await this.operation(signal=>this.ports.synthesize(index,id,signal,this.identities[index]),65000,'voice_timeout')}
          catch(error){if(['voice_busy','voice_segment_pending'].includes(error.message)&&retries++<3){this.requests.delete(id);await this.wait(350);continue}throw error}
          this.requests.delete(id);retries=0;if(this.cancelled)break;
          if(result.segmentId!==this.identities[index])throw Error('voice_source_changed');
          if(result.blob.size>8*1024*1024)throw Error('voice_audio_limit');
          const metric={index,request_ms:performance.now()-at,request_at:at,server:result.metrics||{},duration_seconds:result.duration};
          this.metrics.segments.push(metric);this.queue.push({url:URL.createObjectURL(result.blob),metric});this.next++;
        }
        if(!this.playing&&!this.paused&&this.queue.length){const item=this.queue.shift();this.playing=this.play(item).catch(error=>this.failure=error).finally(()=>{this.playing=null;this.wake()})}
        if(state.terminal&&this.next===state.segment_count&&!this.playing&&!this.queue.length){if(!this.played)throw Error('voice_no_readable_text');break}
        await this.wait();
      }
      if(this.cancelled)outcome='cancelled';
    }catch(error){outcome=error.message||'audio_failed'}
    finally{
      for(const controller of this.controllers)controller.abort({code:'voice_cancelled'});
      for(const id of this.requests)this.ports.cancel(id);
      this.requests.clear();this.audio.pause();this.cancelPlay?.();if(this.playing)await this.playing;
      this.audio.removeAttribute('src');this.audio.load();for(const item of this.queue)URL.revokeObjectURL(item.url);this.queue=[];
      this.wake();for(const timer of this.timers)clearTimeout(timer);this.timers.clear();
      this.metrics.outcome=outcome;this.metrics.played=this.played;this.metrics.elapsed_ms=performance.now()-this.started;
      this.resolve({outcome,audio_start_ms:this.metrics.first_audio_at===null?null:this.metrics.first_audio_at-(this.metrics.segments[0]?.request_at||this.started),
        first_audio_at:this.metrics.first_audio_at,progressive:true,metrics:this.metrics});
    }
  }
  pause(){this.paused=true;this.audio.pause();this.ports.state('Lectura en pausa')}
  resume(){this.paused=false;if(this.playing)this.audio.play().then(()=>this.ports.state('Leyendo')).catch(()=>this.failure=Error('autoplay_blocked'));this.wake()}
  async cancel(){this.cancelled=true;for(const controller of this.controllers)controller.abort({code:'voice_cancelled'});this.audio.pause();this.cancelPlay?.();this.wake();await this.work}
}
if(typeof module!=='undefined')module.exports={JarvisSpeechQueue};else globalThis.JarvisSpeechQueue=JarvisSpeechQueue;
