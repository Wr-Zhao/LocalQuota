const host='local.win.localquota';
const native=payload=>chrome.runtime.sendNativeMessage(host,payload);
const labels={
  ok:'已同步', account:'账号不匹配，请核对登录顺序和绑定邮箱',setup:'请先在 LocalQuota 启用账号',
  no_window:'请保持至少一个普通浏览器窗口',host:'连接器未响应，请核对浏览器和安装路径',
  format:'用量格式变化，已保留旧记录',login:'请重新登录 Google',redirect:'无法确认跳转目标，请检查网络和 Google 登录状态', timeout:'用量页加载超时',
  dom_miss:'未识别用量周期，请核对中英文用量页',email_miss:'未识别当前账号，请核对登录状态',
  interrupted:'后台标签已切换、固定或关闭',page:'用量页未就绪，请检查网络和登录状态'
};
async function status(code) {
  if (code!=='ok') console.warn('LocalQuota',code);
  await chrome.action.setBadgeBackgroundColor({color:code==='ok'?'#14745b':'#a14220'});
  await chrome.action.setBadgeText({text:code==='ok'?'✓':'!'});
  await chrome.action.setTitle({title:(labels[code]||labels.page)+' · '+new Date().toLocaleTimeString()+' · 点击重试'});
}
function isUsage(url) {
  try {
    const u=new URL(url);
    return u.origin==='https://gemini.google.com' && /^\/(?:u\/\d+\/)?usage\/?$/.test(u.pathname);
  } catch { return false; }
}

const scans=new Map();
const byTab=new Map();
let tabStorage=Promise.resolve();
function track(id, marker) {
  const next=tabStorage.catch(()=>{}).then(async()=>{
    const {temporaryTabs=[]}=await chrome.storage.session.get('temporaryTabs');
    const tabs=temporaryTabs.filter(tab=>tab.id!==id);
    if (marker) tabs.push({id,marker});
    await chrome.storage.session.set({temporaryTabs:tabs});
  });
  tabStorage=next;
  return next;
}
async function closeTab(id,marker,allowActive=false) {
  const tab=await chrome.tabs.get(id).catch(()=>null);
  const url=tab?.pendingUrl || tab?.url;
  if (tab && !tab.pinned && (!tab.active || allowActive) && isUsage(url)
      && new URL(url).hash===marker) {
    await chrome.tabs.remove(id).catch(()=>{});
  }
}
const cleanup=async()=>{
  const {temporary,temporaryTabs=[]}=await chrome.storage.session.get(['temporary','temporaryTabs']);
  for (const {id,marker} of temporaryTabs) await closeTab(id,marker);
  // Upgrade from the single temporary tab used by the previous worker.
  if (Number.isInteger(temporary)) {
    const tab=await chrome.tabs.get(temporary).catch(()=>null);
    if (tab && !tab.active && !tab.pinned && isUsage(tab.url)
        && new URL(tab.url).searchParams.has('authuser')) await chrome.tabs.remove(tab.id).catch(()=>{});
  }
  await chrome.storage.session.remove(['temporary','temporaryTabs']);
};
const initialized=cleanup().catch(()=>{});
let port, running, pending;
let configuration=Promise.resolve();
async function retry() {
  const {delay=0.5}=await chrome.storage.session.get('delay');
  await chrome.alarms.create('reconnect',{delayInMinutes:delay});
  await chrome.storage.session.set({delay:Math.min(10,delay*2)});
}
function listen() {
  if (port) return;
  const conn=chrome.runtime.connectNative(host);
  port=conn;
  conn.onMessage.addListener(message=>{
    if (message.ready) chrome.storage.session.remove('delay');
    if (typeof message.refresh==='string') void manualRequest(message.refresh);
    if (message.configure) void sync('configure');
  });
  conn.onDisconnect.addListener(()=>{
    void chrome.runtime.lastError;
    if (conn!==port) return;
    port=null;
    void retry();
  });
  conn.postMessage({op:'watch'});
}
const config=()=>native({op:'config',bindings:true});
function configure() {
  const next=configuration.catch(()=>{}).then(async()=>{
    const conf=await config();
    if (!Array.isArray(conf.bindings)) throw Error('config');
    if (!conf.bindings.length) {
      const old=port;
      port=null;
      old?.disconnect();
      await chrome.alarms.clear('quota');
      await chrome.alarms.clear('reconnect');
      await chrome.alarms.create('check',{periodInMinutes:10});
      return conf;
    }
    await chrome.alarms.clear('check');
    await chrome.alarms.clear('reconnect');
    listen();
    if (!conf.interval) await chrome.alarms.clear('quota');
    else if ((await chrome.alarms.get('quota'))?.periodInMinutes!==conf.interval)
      await chrome.alarms.create('quota',{periodInMinutes:conf.interval});
    return conf;
  });
  configuration=next;
  return next;
}
async function sync(reason,request={}) {
  if (reason==='configure'||reason==='reconnect') {
    try { await configure(); } catch { if (!port) await retry(); }
    return;
  }
  if (running) {
    if (reason==='manual') {
      const replaced=pending?.request.wake;
      if (replaced) {
        replaced.finish({error:'interrupted'});
        void release(replaced).catch(()=>{});
      }
      pending={reason,request};
      running.abort();
    } else if (!pending) pending={reason,request};
    return;
  }
  const controller=new AbortController();
  running=controller;
  try {
    await initialized;
    const conf=await configure();
    const {signal}=controller;
    if (signal.aborted) return;
    const targets=conf.bindings.filter(row=>!request.account || row.account===request.account);
    if (!targets.length) return await status('setup');
    if (!conf.interval && reason!=='manual') return;
    const window=request.wake?.windowId!=null ? {id:request.wake.windowId}
      : (await chrome.windows.getAll({windowTypes:['normal']})).find(w=>!w.incognito);
    if (signal.aborted) return;
    if (!window) {
      for (const {account} of targets) await native({op:'issue',account,code:'no_window'});
      return await status('no_window');
    }
    const saved=new Set(), results=[];
    const bindings=new Map(conf.bindings.map(row=>[row.account,row]));
    async function save(data,slot) {
      const result=await native({op:'save',slot,...data});
      if (result.status==='ok') saved.add(data.account);
      return result.status;
    }
    const queue=[...targets].sort((a,b)=>Number(b.slot===request.wakeSlot)-Number(a.slot===request.wakeSlot));
    async function readQueue() {
      while (queue.length && !signal.aborted) {
        const row=queue.shift();
        const latest=await config();
        if (signal.aborted) return;
        if (!latest.bindings?.some(b=>b.account===row.account && b.slot===row.slot)
            || (!latest.interval && reason!=='manual')) continue;
        const wake=row.slot===request.wakeSlot ? request.wake : null;
        let data=await scan(window.id,row.slot,signal,wake);
        if (['timeout','dom_miss'].includes(data.error) && !signal.aborted) {
          const check=await config();
          if (check.bindings?.some(b=>b.account===row.account && b.slot===row.slot)
              && (reason==='manual'||check.interval)) {
            data=await scan(window.id,row.slot,signal);
          }
        }
        if (signal.aborted) return;
        let result=data.error || 'account';
        if (!data.error && data.account===row.account) result=await save(data,row.slot);
        results.push({row,data,result});
      }
    }
    const lanes=await Promise.allSettled([0,1].map(()=>readQueue().catch(error=>{
      controller.abort();
      throw error;
    })));
    const failedLane=lanes.find(lane=>lane.status==='rejected');
    if (failedLane) throw failedLane.reason;
    if (signal.aborted) return;
    const counts=new Map();
    for (const {data} of results) {
      if (data.account) counts.set(data.account,(counts.get(data.account)||0)+1);
    }
    const locations=[];
    for (const entry of results) {
      if (signal.aborted) return;
      const {row,data}=entry;
      const binding=bindings.get(data.account);
      if (!binding || counts.get(data.account)!==1) continue;
      if (entry.result==='account' && !saved.has(data.account)) entry.result=await save(data,row.slot);
      if (entry.result==='ok') locations.push({account:data.account,from:binding.slot,pathname:data.pathname});
    }
    if (signal.aborted) return;
    if (locations.length) await native({op:'relocate',locations});
    const failures=[];
    for (const {row,result} of results) {
      if (signal.aborted) return;
      if (saved.has(row.account)) continue;
      const code=result==='ok' ? 'account' : result;
      failures.push(code);
      await native({op:'issue',account:row.account,code});
    }
    await status(failures[0] || (results.length?'ok':'setup'));
  } catch {
    await status('host');
    if (!port) await retry();
  } finally {
    if (request.wake) {
      request.wake.finish({error:'interrupted'});
      await release(request.wake).catch(()=>{});
    }
    running=null;
    if (pending) {
      const next=pending;
      pending=null;
      void sync(next.reason,next.request);
    }
  }
}

function monitor(marker,tab,wake=false) {
  let resolve;
  const promise=new Promise(done=>{ resolve=done; });
  const job={marker,id:tab?.id,windowId:tab?.windowId,wake,promise,keep:false};
  const deadline=setTimeout(()=>job.finish({error:'timeout'}),40000);
  job.finish=data=>{ clearTimeout(deadline); resolve(data); };
  scans.set(marker,job);
  if (tab) byTab.set(tab.id,job);
  return job;
}
async function release(job) {
  if (scans.get(job.marker)!==job) return;
  scans.delete(job.marker);
  if (job.id==null) return;
  try {
    if (!job.keep) await closeTab(job.id,job.marker,job.wake);
  } finally {
    byTab.delete(job.id);
    await track(job.id);
  }
}
function inspect(job,tab) {
  if (tab.pinned || (tab.active && !job.wake)) {
    job.keep=true;
    job.finish({error:'interrupted'});
    return;
  }
  if (tab.pendingUrl && !tab.url) return;
  if (tab.url?.startsWith('https://accounts.google.com/')) job.finish({error:'login'});
  else if (tab.status==='complete' && !isUsage(tab.url)) {
    job.finish({error:tab.url?'page':'redirect'});
  }
}
async function scan(windowId,slot,signal,wake) {
  if (signal.aborted) return {error:'interrupted'};
  const marker='#lq-scan='+crypto.randomUUID();
  const job=wake || monitor(marker);
  const abort=()=>job.finish({error:'interrupted'});
  signal.addEventListener('abort',abort,{once:true});
  try {
    if (!wake) {
      const tab=await chrome.tabs.create({
        windowId,active:false,url:'https://gemini.google.com/u/'+slot+'/usage?hl=zh-CN'+marker
      });
      job.id=tab.id;
      byTab.set(tab.id,job);
      await track(tab.id,marker);
      inspect(job,await chrome.tabs.get(tab.id));
    }
    return await job.promise;
  } catch {
    return {error:'interrupted'};
  } finally {
    signal.removeEventListener('abort',abort);
    abort();
    await release(job);
  }
}

async function manualRequest(id, sender) {
  try {
    await initialized;
    if (sender && new URL(sender.url).hash!=='#lq-sync='+id) return false;
    const claim=await native({op:'claim',id,wake:Boolean(sender)});
    if (claim.status!=='ok') return false;
    const request={account:claim.account,wakeSlot:claim.wakeSlot};
    if (sender) {
      const marker='#lq-sync='+id;
      request.wake=monitor(marker,sender.tab,true);
      await track(sender.tab.id,marker);
    }
    void sync('manual',request);
    return true;
  } catch {
    return false;
  }
}
async function passiveSave(data) {
  if (data.error) return;
  const conf=await configure();
  const row=conf.bindings.find(row=>row.account===data.account);
  if (!row) return;
  if ((await native({op:'save',...data})).status==='ok') {
    await native({op:'relocate',locations:[{account:data.account,from:row.slot,pathname:data.pathname}]});
  }
}

chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  if (sender.id!==chrome.runtime.id || sender.frameId!==0 || !sender.tab || sender.tab.incognito || !isUsage(sender.url)) return;
  if (msg.type==='usage-wake') {
    void manualRequest(msg.id,sender).then(reply);
    return true;
  }
  const job=byTab.get(sender.tab.id) || scans.get(msg.marker);
  if (job && job.id!=null && job.id!==sender.tab.id) return;
  if (msg.type==='usage-interaction' && job) {
    job.keep=true;
    job.finish({error:'interrupted'});
  }
  if (msg.type!=='usage-result' || new URL(sender.url).pathname!==msg.pathname) return;
  const data={...msg.data,pathname:msg.pathname};
  if (job) {
    if (msg.interacted || sender.tab.pinned || (!job.wake && sender.tab.active)) {
      job.keep=true;
      job.finish({error:'interrupted'});
    } else job.finish(data);
  } else if (!/^#lq-(?:sync|scan)=/.test(msg.marker)) {
    void passiveSave(data).catch(()=>{});
  }
});
chrome.tabs.onUpdated.addListener((id,change,tab)=>{
  const job=byTab.get(id);
  if (job) inspect(job,tab);
});
chrome.tabs.onRemoved.addListener(id=>byTab.get(id)?.finish({error:'interrupted'}));
chrome.tabs.onActivated.addListener(({tabId})=>{
  const job=byTab.get(tabId);
  if (job) {
    job.keep=true;
    job.finish({error:'interrupted'});
  }
});

chrome.runtime.onInstalled.addListener(()=>sync('startup'));
chrome.runtime.onStartup.addListener(()=>sync('startup'));
chrome.alarms.onAlarm.addListener(a=>{
  if (['quota','check','reconnect'].includes(a.name)) return sync(a.name);
});
chrome.action.onClicked.addListener(()=>sync('manual'));
chrome.windows.onCreated.addListener(()=>{ if (!port) void sync('reconnect'); });
chrome.windows.onFocusChanged.addListener(id=>{ if (id>=0 && !port) void sync('reconnect'); });
void sync('configure');
