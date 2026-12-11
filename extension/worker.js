const host='local.mac.localquota';
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const native=payload=>chrome.runtime.sendNativeMessage(host,payload);
const labels={ok:'已同步',account:'账号不匹配，未写入。请在小组件重新绑定',setup:'请先在 LocalQuota 绑定账号',page:'用量页未就绪，请检查登录状态和简体中文界面',host:'请重新安装本机连接器',format:'用量格式变化，已保留旧记录'};
async function status(code) {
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
let port;
function listen() {
  if (port) return;
  port=chrome.runtime.connectNative(host);
  port.onMessage.addListener(message=>{if(message.refresh) sync();});
  port.onDisconnect.addListener(()=>{void chrome.runtime.lastError;port=null;});
  port.postMessage({op:'watch'});
}
let busy=false;
async function sync() {
  if(busy) return;
  busy=true;
  try {
    await cleanup();
    const conf=await native({op:'config'});
    if(conf.slots) listen();
    if(!conf.slots?.length) return await status('setup');
    const [window]=await chrome.windows.getAll({windowTypes:['normal']}).then(ws=>ws.filter(w=>!w.incognito));
    if(!window) return;
    let outcome='ok';
    for(const slot of conf.slots) {
      if(!Number.isInteger(slot)||slot<0||slot>99) continue;
      const result=await scan(window.id,slot);
      if(result!=='ok') outcome=result;
      await cleanup();
    }
    await status(outcome);
  } catch {await status('host');}
  finally {try {await cleanup();} finally {busy=false;}}
}
async function scan(windowId,slot) {
    const t=await chrome.tabs.create({windowId,active:false,url:'https://gemini.google.com/usage?authuser=' + slot + '&hl=zh-CN'});
    await chrome.storage.session.set({temporary:t.id});
    for(let i=0;i<24;i++){
      await pause(850);
      let tab;
      try {tab=await chrome.tabs.get(t.id);} catch {break;}
      if(tab.active || tab.pinned) break;
      if(tab.status!=='complete'||!isUsage(tab.url)) continue;
      const data=await chrome.tabs.sendMessage(t.id,'quota',{frameId:0}).catch(()=>null);
      if(data) {
        const result=await native({op:'save',slot,...data});
        return result.status;
      }
    }
    return 'page';
}
async function start() {
  await chrome.alarms.create('quota',{periodInMinutes:10});
  await sync();
}
chrome.runtime.onInstalled.addListener(start);
chrome.runtime.onStartup.addListener(start);
chrome.alarms.onAlarm.addListener(a=>{if(a.name==='quota') sync();});
chrome.action.onClicked.addListener(sync);
