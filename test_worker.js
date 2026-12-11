const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const store={}, alarms={}, issues=[], logs=[];
const event=()=>({addListener(fn){this.fire=fn;}});
let conf={slots:[],interval:10}, windows=[], connections=0, closed=0, conn, created=0;
let responses=[], tab, saved=0;
const chrome={
  runtime:{
    onInstalled:event(),onStartup:event(),
    async sendNativeMessage(name,msg) {
      if (msg.op==='config') return conf;
      if (msg.op==='issue') issues.push(msg.code);
      if (msg.op==='save') saved++;
      return {status:'ok'};
    },
    connectNative(){
      connections++;
      return conn={onMessage:event(),onDisconnect:event(),postMessage(){},disconnect(){closed++;}};
    }
  },
  action:{onClicked:event(),setBadgeBackgroundColor(){},setBadgeText(){},setTitle(){}},
  windows:{getAll:async()=>windows},
  tabs:{
    create:async opts=>(tab={...opts,id:++created,status:'complete'}),
    get:async()=>tab,sendMessage:async()=>responses.shift(),remove:async()=>{tab=null;}
  },
  storage:{session:{get:async()=>store,set:async x=>Object.assign(store,x),remove:async k=>delete store[k]}},
  alarms:{onAlarm:event(),get:async k=>alarms[k],create:async(k,a)=>{alarms[k]=a;},clear:async k=>delete alarms[k]}
};
const ctx=vm.createContext({chrome,URL,console:{warn:(_,code)=>logs.push(code)},setTimeout:fn=>setImmediate(fn)});
vm.runInContext(fs.readFileSync('extension/worker.js','utf8'),ctx);
(async()=>{
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(connections,0);
  assert.equal(created,0);
  conf={slots:[1],interval:0};
  await chrome.runtime.onStartup.fire();
  assert.equal(connections,1);
  assert.equal(created,0);
  assert.equal(alarms.quota,undefined);
  windows=[{id:1,incognito:true}];
  await chrome.action.onClicked.fire();
  assert.deepEqual(issues,['no_window']);
  assert.ok(logs.includes('no_window'));
  conn.onDisconnect.fire();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(alarms.reconnect.delayInMinutes,0.5);
  await ctx.sync('reconnect');
  assert.equal(connections,2);
  assert.equal(created,0);
  windows=[{id:3,incognito:false}];
  responses=[{error:'dom_miss'},{account:'fixture'}];
  await chrome.action.onClicked.fire();
  assert.equal(created,2);
  assert.equal(saved,1);
  assert.equal(tab,null);
  conf.interval=30;
  await ctx.sync('configure');
  assert.equal(alarms.quota.periodInMinutes,30);
  // A hidden redirect is ambiguous. Only identify login if the destination is known.
  const origCreate=chrome.tabs.create;
  chrome.tabs.create=async opts=>(tab={id:++created,status:'complete',active:false,pinned:false});
  await chrome.action.onClicked.fire();
  assert.equal(created,3);
  assert.equal(issues.at(-1),'redirect');
  assert.ok(tab);
  chrome.tabs.create=async opts=>(tab={...opts,id:++created,status:'complete',url:'https://accounts.google.com/signin'});
  await chrome.action.onClicked.fire();
  assert.equal(issues.at(-1),'login');
  assert.equal(saved,1);
  assert.ok(tab);
  chrome.tabs.create=origCreate;
  conf.slots=[];
  await ctx.sync('configure');
  assert.equal(closed,1);
  assert.equal(alarms.quota,undefined);
  console.log('Background worker tests passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
