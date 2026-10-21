const {JarvisSpeechQueue}=require('../../src/jarvis/interfaces/speech_queue.js');
const {randomUUID}=require('node:crypto'),assert=require('node:assert/strict'),http=require('node:http');
let input='';process.stdin.setEncoding('utf8');process.stdin.on('data',s=>input+=s);
process.stdin.on('end',async()=>{try{
 const spec=JSON.parse(input),played=[];let terminal=false,startedBeforeTerminal=false;
 class Audio extends EventTarget{
  play(){queueMicrotask(()=>this.dispatchEvent(new Event('playing')));this.timer=setTimeout(()=>this.dispatchEvent(new Event('ended')),20);return Promise.resolve()}
  pause(){clearTimeout(this.timer)}removeAttribute(){}load(){}
 }
 // Node fetch rewrites Host; the real HTTP client must send this fixture's pinned origin.
 const request=(path,body,signal)=>new Promise((resolve,reject)=>{const encoded=body?JSON.stringify(body):undefined,headers={...spec.headers,...(encoded?{'Content-Length':Buffer.byteLength(encoded)}:{})};
  const req=http.request(spec.base+path,{method:body?'POST':'GET',headers,signal},res=>{const chunks=[];let size=0;res.on('error',reject);res.on('data',b=>{size+=b.length;if(size>8*1024*1024)res.destroy(Error('audio_limit'));else chunks.push(b)});res.on('end',()=>{const raw=Buffer.concat(chunks);if(res.statusCode!==200){reject(Error(JSON.parse(raw).code));return}resolve({json:async()=>JSON.parse(raw),blob:async()=>new Blob([raw]),headers:{get:key=>res.headers[key.toLowerCase()]}})})});req.on('error',reject);req.end(encoded)});
 const q=new JarvisSpeechQueue({audio:new Audio(),identifier:randomUUID,speed:()=>1,state:()=>{},
  status:async signal=>{const state=await(await request(spec.path,null,signal)).json();terminal=state.terminal;return state},
  synthesize:async(index,id,signal,segmentId)=>{const r=await request('/api/voice',{request_id:id,conversation_id:spec.conversation,message_id:spec.message,segment_index:index,segment_id:segmentId},signal);return {blob:await r.blob(),segmentId:r.headers.get('X-Jarvis-Segment-ID')}},
  playing:(now,metric)=>{if(!played.length)startedBeforeTerminal=!terminal;played.push(metric.index)},
  cancel:id=>request('/api/voice/cancel',{request_id:id}).catch(()=>{})});
 const result=await q.done;assert.equal(result.outcome,'ended');
 console.log(JSON.stringify({played,startedBeforeTerminal,pendingResources:q.timers.size+q.controllers.size+q.requests.size+q.queue.length}));
}catch(error){console.error(error);process.exitCode=1}finally{http.globalAgent.destroy()}});
