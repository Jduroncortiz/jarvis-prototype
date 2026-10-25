const assert=require('node:assert/strict');
const {JarvisVoiceCycle,responseFailure}=require('../../src/jarvis/interfaces/voice_cycle.js');
const tick=()=>new Promise(r=>setImmediate(r));
const wait=async test=>{for(let n=0;n<100&&!test();n++)await tick();assert(test())};
async function scenario(response,expected){
 const metrics=[],states=[];let hooks,submits=0;
 const cycle=new JarvisVoiceCycle({identifier:()=> 'synthetic',
  capture:()=>({initialize:async()=>{},pause:async()=>{},close:async()=>{},listen:async h=>{hooks=h}}),
  cancel:async()=>{},state:(s,d)=>states.push([s,d]),transcript:()=>{},metrics:m=>metrics.push(m),
  transcribe:async()=>({text:'Find a public song link.',transcription_seconds:.1,metrics:{controlled:true}}),
  submit:async()=>{submits++;return response},speak:async()=>{throw Error('must_not_speak_failed_turn')}
 });
 await cycle.start('owner-A/conversation-A');hooks.end(new Float32Array(16000),{});
 await wait(()=>cycle.state==='error');assert.equal(submits,1);
 assert.equal(metrics.length,1);assert.equal(metrics[0].failure.code,expected);
 assert.equal(metrics[0].stt_metrics.controlled,true);assert.equal(metrics[0].stt_server_seconds,.1);
 assert.notEqual(metrics[0].failure.origin,'recognition');assert.equal(cycle.timers.size,0);
 assert.equal(states.at(-1)[1].failure.code,expected);await cycle.stop();
}
(async()=>{
 await scenario({finish_reason:'error',code:'engines_unavailable'},'search_failed');
 await scenario({finish_reason:'error',resolution_reason:'no_search_content'},'search_failed');
 await scenario({finish_reason:'timeout',failure_phase:'revise'},'coordinator_timeout');
 await scenario({finish_reason:'error',code:'invalid_decision'},'response_incomplete');
 await scenario({finish_reason:'error',code:'source_requirement_unmet'},'evidence_missing');
 assert.equal(responseFailure({finish_reason:'error',code:'source_requirement_unmet'}).origin,'coordinator');
 assert.equal(responseFailure({finish_reason:'stop'}),null);
 let finish, hooks;const metrics=[],submits=[];
 const cycle=new JarvisVoiceCycle({identifier:()=> 'one',state:()=>{},transcript:()=>{},metrics:m=>metrics.push(m),cancel:async()=>{},
  capture:()=>({initialize:async()=>{},pause:async()=>{},close:async()=>{},listen:async h=>{hooks=h}}),
  transcribe:async()=>({text:'Public text'}),submit:async(...args)=>{submits.push(args);return new Promise(r=>finish=r)},
  speak:async()=>{throw Error('stale_audio')}
 });
 await cycle.start('A');hooks.end(new Float32Array(16000),{});await wait(()=>!!finish);
 await cycle.pause('background');finish({finish_reason:'stop',item:'A'});await tick();
 assert.equal(metrics.length,1);assert.equal(metrics[0].failure.origin,'lifecycle');
 assert.equal(metrics[0].failure.code,'background');assert.equal(submits.length,1);
 await cycle.start('B');await cycle.stop();assert.equal(submits.length,1);
 console.log('voice origins: search/coordinator/STT-success/background separated; no resubmit or stale audio');
})().catch(e=>{console.error(e);process.exitCode=1});
