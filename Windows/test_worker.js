const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto');
const store={}, alarms={}, messages=[], logs=[];
const event=()=>({addListener(fn){this.fire=fn;}});
const tabs=new Map(), removed=[];
const bindings=[{slot:0,account:'first'},{slot:1,account:'second'},{slot:2,account:'third'}];
let conf={bindings:[],interval:10}, windows=[], connections=0, closed=0, conn;
let created=0, claim;
function put(url,options={}) {
  const tab={windowId:3,id:++created,status:'complete',active:false,url,...options};
  tabs.set(tab.id,tab);
  return tab;
}
const chrome={
  runtime:{
    id:'test',onInstalled:event(),onStartup:event(),onMessage:event(),
    async sendNativeMessage(name,msg) {
      if (msg.op==='config') return conf;
      messages.push(msg);
      if (msg.op==='claim') {
        if (claim?.id!==msg.id || Boolean(claim.wake)!==msg.wake) return {status:'interrupted'};
        const result=claim;
        claim=null;
        return {status:'ok',...result};
      }
      return {status:'ok'};
    },
    connectNative(){
      connections++;
      return conn={onMessage:event(),onDisconnect:event(),postMessage(){},disconnect(){closed++;}};
    }
  },
  action:{onClicked:event(),setBadgeBackgroundColor(){},setBadgeText(){},setTitle(){}},
  windows:{getAll:async()=>windows,onCreated:event(),onFocusChanged:event()},
  tabs:{
    onUpdated:event(),onRemoved:event(),onActivated:event(),
    create:async ({url,...opts})=>put(url,opts),
    async get(id){if(!tabs.has(id)) throw Error('gone'); return tabs.get(id);},
    async remove(id){tabs.delete(id);removed.push(id);chrome.tabs.onRemoved.fire(id);}
  },
  storage:{session:{
    get:async()=>({...store}),set:async x=>Object.assign(store,x),
    remove:async keys=>{for(const k of Array.isArray(keys)?keys:[keys]) delete store[k];}
  }},
  alarms:{onAlarm:event(),get:async k=>alarms[k],create:async(k,a)=>{alarms[k]=a;},clear:async k=>delete alarms[k]}
};
const ctx=vm.createContext({
  chrome,URL,AbortController,crypto:{randomUUID},setTimeout,clearTimeout,
  console:{warn:(_,code)=>logs.push(code)}
});
vm.runInContext(fs.readFileSync('extension/worker.js','utf8'),ctx);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const workerBusy=()=>vm.runInContext('Boolean(running)',ctx);
async function until(test) {
  for(let i=0;i<100;i++) {
    if (test()) return;
    await tick();
  }
  assert.fail('Worker did not reach the expected state');
}
function send(tab,msg) {
  return new Promise(resolve=>{
    const kept=chrome.runtime.onMessage.fire(msg,{id:'test',frameId:0,tab,url:tab.url},resolve);
    if (!kept) resolve();
  });
}
function result(tab,data,pathname=new URL(tab.url).pathname) {
  return send(tab,{type:'usage-result',marker:new URL(tab.url).hash,pathname,data});
}
const usage=()=>[...tabs.values()].filter(t=>t.url.includes('#lq-scan='));
const issues=()=>messages.filter(m=>m.op==='issue');
const saves=()=>messages.filter(m=>m.op==='save');
const direct=slot=>'https://gemini.google.com/u/'+slot+'/usage';
(async()=>{
  await tick();
  assert.equal(connections,0);
  conf={bindings:bindings.slice(0,1),interval:0};
  await chrome.runtime.onStartup.fire();
  assert.equal(connections,1);
  assert.equal(created,0);
  assert.equal(alarms.quota,undefined);
  windows=[{id:1,incognito:true}];
  await chrome.action.onClicked.fire();
  assert.equal(issues().at(-1).code,'no_window');
  conn.onDisconnect.fire();
  await tick();
  assert.equal(alarms.reconnect.delayInMinutes,0.5);
  chrome.windows.onFocusChanged.fire(3);
  await until(()=>connections===2);
  assert.equal(created,0);

  windows=[{id:3,incognito:false}];
  conf={bindings,interval:3};
  messages.length=0;
  const round=chrome.action.onClicked.fire();
  await until(()=>usage().length===2);
  const [first,second]=usage();
  assert.match(first.url,/\/u\/0\/usage\?hl=zh-CN/);
  assert.match(second.url,/\/u\/1\/usage\?hl=zh-CN/);
  await result(first,{account:'first'});
  await until(()=>usage().some(t=>t.url.includes('/u/2/')));
  assert.equal(saves()[0].account,'first');
  const third=usage().find(t=>t.url.includes('/u/2/'));
  await result(second,{account:'first'});
  await result(third,{account:'first'});
  await round;
  assert.deepEqual(saves().map(m=>m.account),['first']);
  assert.deepEqual(issues().map(m=>m.account).sort(),['second','third']);
  assert.equal(usage().length,0);
  assert.equal(alarms.quota.periodInMinutes,3);

  conf={bindings:bindings.slice(0,2),interval:5};
  messages.length=0;
  const swap=chrome.action.onClicked.fire();
  await until(()=>usage().length===2);
  await result(usage()[0],{account:'second'});
  await result(usage()[1],{account:'first'});
  await swap;
  assert.equal(alarms.quota.periodInMinutes,5);
  assert.equal(issues().length,0);
  const locations=messages.find(m=>m.op==='relocate').locations;
  assert.equal(locations.length,2);
  assert.equal(locations.find(r=>r.account==='second').pathname,'/u/0/usage');

  const personal=put(direct(2),{active:true});
  await result(personal,{account:'first'});
  await until(()=>saves().length===3);
  assert.ok(tabs.has(personal.id));

  messages.length=0;
  const background=chrome.alarms.onAlarm.fire({name:'quota'});
  await until(()=>usage().length===2);
  const oldIds=usage().map(t=>t.id);
  claim={id:randomUUID(),account:'second'};
  conn.onMessage.fire({refresh:claim.id});
  await background;
  await until(()=>usage().length===1 && !oldIds.includes(usage()[0].id));
  assert.match(usage()[0].url,/\/u\/1\/usage/);
  assert.ok(oldIds.every(id=>removed.includes(id)));
  await result(usage()[0],{account:'second'});
  await until(()=>!workerBusy());
  assert.deepEqual(saves().map(m=>m.account),['second']);
  assert.equal(issues().length,0);

  claim={id:randomUUID(),account:'second',wake:true,wakeSlot:1};
  const wake=put(direct(1)+'#lq-sync='+claim.id,{active:true});
  assert.equal(await send(wake,{type:'usage-wake',id:claim.id}),true);
  await result(wake,{account:'second'});
  await until(()=>!workerBusy());
  assert.ok(removed.includes(wake.id));
  assert.equal(usage().length,0);

  conf={bindings:bindings.slice(0,1),interval:0};
  messages.length=0;
  const trial=chrome.action.onClicked.fire();
  await until(()=>usage().length===1);
  const old=usage()[0].id;
  await result(usage()[0],{error:'dom_miss'});
  await until(()=>usage().length===1 && usage()[0].id!==old);
  const redirect=usage()[0];
  redirect.url=undefined;
  chrome.tabs.onUpdated.fire(redirect.id,{},redirect);
  await trial;
  assert.equal(issues().at(-1).code,'redirect');
  assert.ok(tabs.has(redirect.id));

  conf={bindings:[],interval:30};
  await ctx.sync('configure');
  assert.equal(closed,1);
  assert.equal(alarms.quota,undefined);
  assert.ok(logs.includes('no_window'));
  console.log('Worker tests passed: reconnect, parallelism, duplicate fallback, passive sync, targeted retry and wake');
})().catch(e=>{console.error(e);process.exitCode=1;});
