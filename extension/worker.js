const host='local.mac.localquota';
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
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
  if(!url) return false;
  const u=new URL(url);
  return u.origin==='https://gemini.google.com' && /^\/(?:u\/\d+\/)?usage\/?$/.test(u.pathname);
}
async function cleanup() {
  const {temporary}=await chrome.storage.session.get('temporary');
  if(typeof temporary!=='number') return;
  await chrome.storage.session.remove('temporary');
  try {
    const t=await chrome.tabs.get(temporary);
    if(!t.active && !t.pinned && isUsage(t.pendingUrl||t.url)) await chrome.tabs.remove(t.id);
  } catch {}
}
let port, busy=false, pending=null;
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
    if (message.refresh) sync('manual');
    if (message.configure) sync('configure');
  });
  conn.onDisconnect.addListener(()=>{
    void chrome.runtime.lastError;
    if (conn!==port) return;
    port=null;
    retry();
  });
  conn.postMessage({op:'watch'});
}
async function configure() {
  const conf=await native({op:'config'});
  if (!Array.isArray(conf.slots)) throw Error('config');
  if (!conf.slots.length) {
    const old=port;
    port=null;
    old?.disconnect();
    await chrome.alarms.clear('quota');
    await chrome.alarms.clear('reconnect');
    // No persistent native process or website visits while paused.
    await chrome.alarms.create('check',{periodInMinutes:10});
    return conf;
  }
  await chrome.alarms.clear('check');
  await chrome.alarms.clear('reconnect');
  listen();
  const periodInMinutes=[0,10,15,30].includes(conf.interval)?conf.interval:10;
  if (!periodInMinutes) await chrome.alarms.clear('quota');
  else if ((await chrome.alarms.get('quota'))?.periodInMinutes!==periodInMinutes)
    await chrome.alarms.create('quota',{periodInMinutes});
  return conf;
}
async function sync(reason) {
  if (busy) {
    if (reason==='manual'||pending!=='manual') pending=reason;
    return;
  }
  busy=true;
  try {
    await cleanup();
    const conf=await configure();
    if (!conf.slots.length) return await status('setup');
    if (reason==='configure'||reason==='reconnect'||(conf.interval===0 && reason!=='manual')) return;
    const [window]=(await chrome.windows.getAll({windowTypes:['normal']})).filter(w=>!w.incognito);
    if(!window) {
      for (const slot of conf.slots) await native({op:'issue',slot,code:'no_window'});
      return await status('no_window');
    }
    const results=[];
    for(const slot of conf.slots) {
      if(!Number.isInteger(slot)||slot<0||slot>99) continue;
      const latest=await native({op:'config'});
      if(!latest.slots?.includes(slot)||(latest.interval===0 && reason!=='manual')) continue;
      let data=await scan(window.id,slot);
      await cleanup();
      if (['timeout','dom_miss'].includes(data.error)) {
        const check=await native({op:'config'});
        if (check.slots?.includes(slot) && (reason==='manual'||check.interval!==0)) {
          data=await scan(window.id,slot);
          await cleanup();
        }
      }
      const result=data.error || (await native({op:'save',slot,...data})).status;
      results.push({slot,data,result});
      if (result!=='ok') await native({op:'issue',slot,code:result});
    }
    if (results.length>1 && results.every(r=>r.data.account) && results.some(r=>r.result==='account')) {
      const slots=results.map(({slot,data})=>({slot,account:data.account}));
      if ((await native({op:'reorder',slots})).status==='ok') {
        for(const r of results.filter(r=>r.result==='account')) {
          r.result=(await native({op:'save',slot:r.slot,...r.data})).status;
        }
      }
    }
    await status(results.find(r=>r.result!=='ok')?.result || (results.length?'ok':'setup'));
  } catch {
    await status('host');
    if (!port) await retry();
  } finally {
    try {await cleanup();} finally {
      busy=false;
      if (pending) {const next=pending; pending=null; sync(next);}
    }
  }
}
async function scan(windowId,slot) {
  const t=await chrome.tabs.create({windowId,active:false,url:'https://gemini.google.com/usage?authuser=' + slot + '&hl=zh-CN'});
  await chrome.storage.session.set({temporary:t.id});
  const deadline=Date.now()+40000;
  let offsite=0;
  while(Date.now()<deadline) {
    await pause(750);
    const tab=await chrome.tabs.get(t.id).catch(()=>null);
    if(!tab || tab.active || tab.pinned) return {error:'interrupted'};
    // Cross-origin URLs may be hidden. Do not request browsing history or wider site permissions.
    if(tab.url?.startsWith('https://accounts.google.com/')) return {error:'login'};
    if(!isUsage(tab.url)) {
      if (tab.status==='complete' && tab.url) return {error:'page'};
      if (tab.status==='complete' && !tab.url && !tab.pendingUrl) {
        if (++offsite>=3) return {error:'redirect'};
      } else {
        offsite=0;
      }
      continue;
    }
    offsite=0;
    const data=await Promise.race([
      chrome.tabs.sendMessage(t.id,'quota',{frameId:0}).catch(()=>null),
      pause(Math.min(22000,deadline-Date.now())).then(()=>({error:'timeout'}))
    ]);
    if(!data) continue;
    const current=await chrome.tabs.get(t.id).catch(()=>null);
    if(!current || current.active || current.pinned || !isUsage(current.url)) return {error:'interrupted'};
    return data;
  }
  return {error:'timeout'};
}

chrome.runtime.onInstalled.addListener(()=>sync('startup'));
chrome.runtime.onStartup.addListener(()=>sync('startup'));
chrome.alarms.onAlarm.addListener(a=>{
  if (['quota','check','reconnect'].includes(a.name)) sync(a.name);
});
chrome.action.onClicked.addListener(()=>sync('manual'));

// Re-establish the listener on service worker wake without a website request.
sync('configure');
