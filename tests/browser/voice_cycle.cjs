const assert=require('node:assert/strict');
const {JarvisVoiceCycle}=require('../../src/jarvis/interfaces/voice_cycle.js');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const wait=async condition=>{for(let n=0;n<100&&!condition();n++)await tick();assert(condition())};
const deferred=()=>{let resolve;const promise=new Promise(done=>resolve=done);return {promise,resolve}};
function fixture(overrides={},limits={}){
 const calls={stt:[],submit:[],speech:[],metrics:[],states:[],closed:0,cancel:0},captures=[];
 const ports={identifier:()=>`utterance-${calls.stt.length+1}`,state:(s,d)=>calls.states.push([s,d]),
 capture:()=>{const c={initialize:async()=>{},listen:async hooks=>{c.hooks=hooks},pause:async()=>{},close:async()=>{c.closed=true;calls.closed++}};captures.push(c);return c},
 cancel:()=>calls.cancel++,transcript:()=>{},metrics:value=>calls.metrics.push(value),
 transcribe:async(audio,key,owner)=>{calls.stt.push({key,owner});return {text:'No son siete, sino dos.',transcription_seconds:.1}},
 submit:async(text,key,owner)=>{calls.submit.push({text,key,owner});return {finish_reason:'stop',item:'saved-owner-message'}},
 speak:async item=>{calls.speech.push(item);return {outcome:'ended',audio_start_ms:15}},...overrides};
 const cycle=new JarvisVoiceCycle(ports,{idle:5000,speech:5000,session:10000,turns:5,...limits});
 return {cycle,calls,captures};
}
async function run(){
 {
  const {cycle,calls,captures}=fixture();await cycle.start('owner-A/conversation-A');const c=captures[0];
  c.hooks.start();c.hooks.end(new Float32Array(16000),{});c.hooks.end(new Float32Array(16000),{});
  await wait(()=>cycle.turn===1&&cycle.state==='listening');assert.equal(calls.submit.length,1);
  c.hooks.start();c.hooks.end(new Float32Array(16000),{});await wait(()=>cycle.turn===2);
  assert.equal(calls.submit.length,2);assert.notEqual(calls.submit[0].key,calls.submit[1].key);
  assert.equal(calls.submit[0].key,calls.stt[0].key);assert.equal(calls.speech.length,2);
  assert.equal(calls.metrics.length,2);await cycle.stop();assert(c.closed);assert.equal(cycle.timers.size,0);
 }
 {
  const late=deferred();const {cycle,calls,captures}=fixture({transcribe:()=>late.promise});
  await cycle.start('A');captures[0].hooks.end(new Float32Array(16000),{});await tick();await cycle.pause();
  late.resolve({text:'Late private A'});await tick();assert.equal(calls.submit.length,0);assert.equal(cycle.state,'paused');
  await cycle.start('B');assert.equal(cycle.conversation,'B');assert.equal(calls.submit.length,0);await cycle.stop();
 }
 {
  const {cycle,calls}=fixture({}, {idle:15});await cycle.start('A');await new Promise(resolve=>setTimeout(resolve,30));
  assert.equal(cycle.state,'paused');assert.equal(calls.stt.length,0);assert.equal(calls.submit.length,0);await cycle.stop();
 }
 {
  const {cycle,calls,captures}=fixture({}, {speech:15});await cycle.start('A');captures[0].hooks.start();
  await new Promise(resolve=>setTimeout(resolve,30));assert.equal(cycle.state,'error');assert.equal(calls.submit.length,0);
  captures[0].hooks.end(new Float32Array(16000),{});await tick();assert.equal(calls.stt.length,0);await cycle.stop();
 }
 {
  const {cycle,calls,captures}=fixture();await cycle.start('A');captures[0].hooks.end(new Float32Array(480001),{});
  await wait(()=>cycle.state==='error');assert.equal(calls.stt.length,0);assert.equal(calls.submit.length,0);await cycle.stop();
 }
 for(const stage of ['transcribe','submit','speak']){
  const {cycle,calls,captures}=fixture({[stage]:async()=>{throw Error('controlled_'+stage)}});
  await cycle.start('A');captures[0].hooks.end(new Float32Array(16000),{});await wait(()=>cycle.state==='error');
  const count=calls.submit.length;await tick();assert.equal(calls.submit.length,count);assert(!cycle.active);assert.equal(cycle.timers.size,0);await cycle.stop();
 }
 {
  const opening=deferred(),closed=[];const {cycle}=fixture({capture:()=>({initialize:()=>opening.promise,close:async()=>closed.push(true)})});
  const start=cycle.start('A');await tick();await cycle.pause();opening.resolve();await start;
  assert(closed.length>=1);assert.equal(cycle.state,'paused');assert(!cycle.active);await cycle.stop();
 }
 {
  const reading=deferred();const {cycle,captures}=fixture({speak:()=>reading.promise});await cycle.start('A');
  captures[0].hooks.end(new Float32Array(16000),{});await wait(()=>cycle.state==='speaking');await cycle.stop();
  reading.resolve({outcome:'ended'});await tick();assert.equal(cycle.state,'ready');assert(!cycle.active);
 }
 console.log('voice cycle: 10 controlled scenarios OK; no pending session/capture timers');
 {
  const opening=deferred(),{cycle,calls}=fixture({capture:()=>({initialize:async()=>{},listen:()=>opening.promise,pause:async()=>{},close:async()=>{}})});
  const start=cycle.start('A');await tick();assert.equal(cycle.state,'initializing');assert(!calls.states.some(([s])=>s==='listening'));opening.resolve();await start;assert.equal(cycle.state,'listening');await cycle.stop();
 }
 {
  const generation=deferred(),speech=deferred();let started=false;
  const {cycle,calls,captures}=fixture({submit:async(text,key,owner,progress)=>{progress({type:'start',assistant_message_id:1});await generation.promise;return {finish_reason:'stop',item:'saved'}},progressive:async()=>{started=true;return speech.promise}});
  await cycle.start('A');captures[0].hooks.end(new Float32Array(16000),{});await wait(()=>started);assert.equal(calls.speech.length,0);generation.resolve();speech.resolve({outcome:'ended',first_audio_at:performance.now(),audio_start_ms:10});await wait(()=>cycle.turn===1);assert(calls.metrics[0].progressive);await cycle.stop();
 }
 console.log('voice cycle additions: microphone readiness and progressive start before generation completion OK');
}
run().catch(error=>{console.error(error);process.exitCode=1});
