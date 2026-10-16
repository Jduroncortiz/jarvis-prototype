// Execute the actual page's state handlers. This is not a visual/browser test.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const {execFileSync}=require('child_process');
const page=execFileSync('python3',['-c','from jarvis.interfaces.chat_page import CHAT_HTML; print(CHAT_HTML)'],
  {env:{...process.env,PYTHONPATH:'src'},encoding:'utf8'});
for(const match of page.matchAll(/<script>([\s\S]*?)<\/script>/g))new vm.Script(match[1]);
const lines=page.split('\n');
const source=['const finishes=','const taskStates=','function label(','function event(']
  .map(prefix=>{const line=lines.find(line=>line.startsWith(prefix));assert(line,prefix);return line}).join('\n');
for(const [reason,task,continuable,expected] of [
  ['timeout','incomplete',true,'Plazo agotado'],
  ['length','incomplete',true,'Límite de salida'],
  ['timeout','error',false,'Error de coordinación'],
  ['stop','resolved',false,'Resuelto']]){
  const controls={'#continue':{},'#notice':{}};
  const item={role:'assistant',label:{},navigation:{resolution:{task_status:task}}};
  const context={q:key=>controls[key],live:{assistant:item},diagnostic:()=>{},follow:()=>{}};
  vm.createContext(context);vm.runInContext(source,context);
  context.event({type:'done',finish_reason:reason,task_status:task,continuable});
  assert.equal(controls['#continue'].hidden,!continuable);
  assert(item.label.textContent.includes(expected),item.label.textContent);
  assert(controls['#notice'].textContent.includes(expected),controls['#notice'].textContent);
}
console.log('Page scripts parse; four real completion-state handlers pass. No visual QA claimed.');
