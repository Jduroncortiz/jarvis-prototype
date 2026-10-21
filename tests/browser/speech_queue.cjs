const assert=require('node:assert/strict');
const {JarvisSpeechQueue}=require('../../src/jarvis/interfaces/speech_queue.js');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
class Audio extends EventTarget{
 constructor(){super();this.timer=null;this.plays=0}
 play(){this.plays++;queueMicrotask(()=>this.dispatchEvent(new Event('playing')));this.timer=setTimeout(()=>this.dispatchEvent(new Event('ended')),15);return Promise.resolve()}
 pause(){clearTimeout(this.timer)}removeAttribute(){}load(){}
}
const blob=()=>new Blob([new Uint8Array(44)]);
const identity=i=>String(i+1).padStart(64,'0');
const manifest=(count,terminal=true)=>({version:1,segment_count:count,segments:Array.from({length:count},(_,index)=>({index,id:identity(index)})),terminal,finish_reason:terminal?'stop':null});
function fixture(extra={}){const calls=[],cancelled=[],audio=new Audio();let id=0;const ports={audio,identifier:()=>String(++id),speed:()=>1,state:()=>{},status:async()=>manifest(4),synthesize:async index=>{calls.push(index);return {blob:blob(),duration:.01,segmentId:identity(index)}},cancel:key=>cancelled.push(key),...extra};return {q:new JarvisSpeechQueue(ports),calls,cancelled,audio}}
(async()=>{
 {const {q,calls}=fixture();const result=await q.done;assert.equal(result.outcome,'ended');assert.deepEqual(calls,[0,1,2,3]);assert.equal(result.metrics.played,4);assert.equal(q.timers.size,0);assert.equal(q.controllers.size,0)}
 {const {q,calls}=fixture({status:async()=>manifest(8,false)});q.pause();await sleep(500);assert(calls.length<=2);assert(q.queue.length<=2);await q.cancel();assert.equal((await q.done).outcome,'cancelled');assert.equal(q.timers.size,0);assert.equal(q.controllers.size,0)}
 {let aborted=false;const {q}=fixture({status:signal=>new Promise((resolve,reject)=>signal.addEventListener('abort',()=>{aborted=true;reject(Error('cancelled'))},{once:true}))});await sleep(10);await q.cancel();assert(aborted);assert.equal(q.controllers.size,0);assert.equal(q.timers.size,0)}
 {const audio=new Audio();audio.play=()=>Promise.reject(Error('blocked'));const {q}=fixture({audio});assert.equal((await q.done).outcome,'autoplay_blocked');assert.equal(q.timers.size,0)}
 {let attempts=0;const {q}=fixture({synthesize:async()=>{attempts++;throw Error('voice_busy')}});assert.equal((await q.done).outcome,'voice_busy');assert.equal(attempts,4);assert.equal(q.timers.size,0)}
 console.log('speech queue: 5 controlled scenarios OK; ordered, bounded and fully cleaned');
 {const played=[];const {q,calls}=fixture({playing:(now,m)=>played.push(m.index)});q.pause();await sleep(350);assert.deepEqual(played,[]);assert(calls.length<=2);q.resume();assert.equal((await q.done).outcome,'ended');assert.deepEqual(calls,[0,1,2,3]);assert.deepEqual(played,[0,1,2,3]);assert.equal(q.timers.size+q.controllers.size,0)}
 {let polls=0;const {q,calls}=fixture({status:async()=>{const s=manifest(2,false);if(polls++)s.segments[0].id='a'.repeat(64);return s}});assert.equal((await q.done).outcome,'voice_source_changed');assert.deepEqual(calls,[0,1]);assert.equal(q.timers.size+q.controllers.size,0)}
 {const {q,audio}=fixture({synthesize:async()=>({blob:blob(),segmentId:'a'.repeat(64)})});assert.equal((await q.done).outcome,'voice_source_changed');assert.equal(audio.plays,0);assert.equal(q.timers.size+q.controllers.size,0)}
 {const {q}=fixture({synthesize:async()=>{throw Error('voice_unavailable')}});assert.equal((await q.done).outcome,'voice_unavailable');assert.equal(q.timers.size+q.controllers.size,0)}
 {const {q}=fixture({status:async()=>({segment_count:4,terminal:true})});assert.equal((await q.done).outcome,'voice_segment_protocol');assert.equal(q.timers.size+q.controllers.size,0)}
 {const {q}=fixture({status:async()=>({...manifest(1),segments:[null]})});assert.equal((await q.done).outcome,'voice_segment_protocol');assert.equal(q.timers.size+q.controllers.size,0)}
 console.log('speech queue: 6 immutable identity/pause/error scenarios OK');
})().catch(e=>{console.error(e);process.exitCode=1});
