// Only read the signed-in account label and the two quota periods.
function extractUsage(doc,diagnostics={}) {
  const accounts = new Set(Array.from(doc.querySelectorAll('a[aria-label], button[aria-label], [role="button"][aria-label]'))
    .map(a => a.getAttribute('aria-label')
      .replace(/\s*[,，]\s*Google One\s*(?:会员|會員|member)\s*$/i, '')
      .match(/^(?:Google 账号|Google 帐号|Google Account)[^@]*?([\w.+-]+@[\w.-]+\.[a-z]+)\s*\)?(?:\s+(?:Pro|Plus|Ultra))?\s*$/i)?.[1]?.toLowerCase())
    .filter(Boolean));
  diagnostics.code=accounts.size ? 'account' : 'email_miss';
  if (accounts.size !== 1) return null;
  diagnostics.code='dom_miss';
  const list = doc.querySelector('ul[aria-label="用量周期"], [role="list"][aria-label="用量周期"], ul[aria-label*="Usage" i], [role="list"][aria-label*="Usage" i]');
  if (!list) return null;
  const parts = Array.from(list.querySelectorAll?.('li, [role="listitem"]') || [], el=>el.innerText).filter(Boolean);
  const heading = /当前用量|每周限额|current usage|weekly limit/gi;
  const rows = {};
  function read(s) {
    const values = [...s.matchAll(/(?:已使用|\bused)\s*:?\s*(\d{1,3})\s*%|(?<![\d.])(\d{1,3})\s*%\s*used\b/gi)];
    if (values.length !== 1) return null;
    const used = Number(values[0][1] ?? values[0][2]);
    const markers=s.split(/重置时间|\bresets?\b(?: time)?/i);
    if (markers.length!==2 || used>100) return null;
    const text=markers[1].replace(/^\s*:?\s*(?:on\s+)?/i,'');
    const calendar=text.match(/^(?:(\d{1,2})\s*月\s*(\d{1,2})\s*日|([a-z]{3,9})\.?\s+(\d{1,2})(?=[,\s])|(\d{1,2})\s+([a-z]{3,9})\.?(?=[,\s]))[,\s]*/i);
    let date='';
    if (calendar) {
      const [,month,day,monthFirst,dayLast,dayFirst,monthLast]=calendar;
      const monthName=(monthFirst || monthLast)?.toLowerCase().replace(/^sept$/,'sep');
      const months='january february march april may june july august september october november december'.split(' ');
      const m=monthName ? months.findIndex(name=>[name,name.slice(0,3)].includes(monthName))+1 : +month;
      const d=Number(day || dayLast || dayFirst);
      if (m<1 || m>12 || d<1 || d>new Date(2000,m,0).getDate()) return null;
      date=m+'月'+d+'日';
    }
    const time=text.slice(calendar?.[0].length ?? 0).match(/^(?:at\s+)?(?:(上午|下午)\s*)?(\d{1,2})(?::(\d{2}))?(?![\d:])(?:\s*([ap]m)\b)?/i);
    if (!time) return null;
    const [,prefix,hours,minutes,suffix]=time;
    if ((prefix && suffix) || (!minutes && !suffix) || Number(minutes ?? '00')>59) return null;
    let hour=Number(hours);
    const meridiem=suffix?.toLowerCase() || (prefix==='上午'?'am':prefix==='下午'?'pm':null);
    if (meridiem) {
      if (hour<1 || hour>12) return null;
      hour=hour%12+(meridiem==='pm'?12:0);
    }
    if (hour>23) return null;
    return {used,reset:date+String(hour).padStart(2,'0')+':'+(minutes ?? '00')};
  }
  const items=parts.length ? parts : [list?.innerText || ''];
  for(const item of items) {
    const s=item.replace(/\s+/g,' ').replaceAll('：',':').replaceAll('％','%');
    const titles=[...s.matchAll(heading)];
    for (const [i,title] of titles.entries()) {
      const key=/当前用量|current/i.test(title[0])?'short':'week';
      const value=read(s.slice(title.index+title[0].length,titles[i+1]?.index));
      if (!value) continue;
      if (rows[key]) return null;
      rows[key]=value;
    }
  }
  return rows.short && rows.week ? {email:[...accounts][0],...rows} : null;
}
function observeUsage() {
  const marker=location.hash;
  const pathname=location.pathname;
  const diagnostics={};
  let finished=false, checking=false, scheduled, interacted=false;
  function interact(event) {
    if (!event.isTrusted) return;
    interacted=true;
    if (/^#lq-(?:sync|scan)=/.test(marker)) {
      chrome.runtime.sendMessage({type:'usage-interaction',marker}).catch(()=>{});
    }
  }
  for (const event of ['pointerdown','keydown']) document.addEventListener(event,interact,true);

  const wake=marker.match(/^#lq-sync=([a-f0-9-]{36})$/);
  const ready=wake
    ? chrome.runtime.sendMessage({type:'usage-wake',id:wake[1]}).catch(()=>false)
    : Promise.resolve(true);

  function stop() {
    finished=true;
    observer.disconnect();
    clearTimeout(timeout);
    clearTimeout(scheduled);
  }
  async function finish(data) {
    if (finished) return;
    stop();
    if (await ready && location.pathname===pathname) {
      await chrome.runtime.sendMessage({
        type:'usage-result',marker,pathname:location.pathname,interacted,data
      }).catch(()=>{});
    }
  }
  async function check() {
    if (finished || checking) return;
    const first=extractUsage(document,diagnostics);
    if (!first) return;
    checking=true;
    const path=location.pathname;
    try {
      await new Promise(resolve=>setTimeout(resolve,180));
      if (finished) return;
      const second=extractUsage(document,diagnostics);
      if (location.pathname!==path || JSON.stringify(first)!==JSON.stringify(second)) {
        schedule();
        return;
      }
      const {email,short,week}=second;
      const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(email));
      const account=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');
      await finish({account,short,week});
    } catch {
      await finish({error:'email_miss'});
    } finally {
      checking=false;
    }
  }
  function schedule() {
    if (finished || scheduled) return;
    scheduled=setTimeout(()=>{ scheduled=null; check(); },180);
  }
  const observer=new MutationObserver(schedule);
  const timeout=setTimeout(()=>finish({error:diagnostics.code || 'dom_miss'}),18000);
  observer.observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['aria-label']});
  check();
  return ()=>{
    stop();
    for (const event of ['pointerdown','keydown']) document.removeEventListener(event,interact,true);
  };
}
if (typeof chrome !== 'undefined') {
  let current, stop;
  function visit() {
    const key=location.pathname+location.search+location.hash;
    if (key===current) return;
    current=key;
    stop?.();
    stop=/^\/(?:u\/\d+\/)?usage\/?$/.test(location.pathname) ? observeUsage() : null;
  }
  globalThis.navigation?.addEventListener('currententrychange',visit);
  visit();
}
if (typeof module !== 'undefined') module.exports=extractUsage;
