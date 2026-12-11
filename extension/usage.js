// Only read the signed-in account label and the two quota periods.
function extractUsage(doc,diagnostics={}) {
  const accounts = new Set(Array.from(doc.querySelectorAll('a[aria-label]'))
    .map(a => a.getAttribute('aria-label').match(/^(?:Google 账号|Google 帐号|Google Account)[^@]*?([\w.+-]+@[\w.-]+\.[a-z]+)\s*\)?\s*$/i)?.[1]?.toLowerCase())
    .filter(Boolean));
  diagnostics.code=accounts.size ? 'account' : 'email_miss';
  if (accounts.size !== 1) return null;
  diagnostics.code='dom_miss';
  const list = doc.querySelector('ul[aria-label="用量周期"], [role="list"][aria-label="用量周期"], ul[aria-label*="Usage" i], [role="list"][aria-label*="Usage" i]');
  const parts = Array.from((list || doc).querySelectorAll?.('li, [role="listitem"]') || [], el=>el.innerText).filter(Boolean);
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
if (typeof chrome !== 'undefined') chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  if (sender.id!==chrome.runtime.id || msg!=='quota' || !/^\/(?:u\/\d+\/)?usage\/?$/.test(location.pathname)) return;
  const diagnostics={};
  let finished=false, checking=false, scheduled=null;
  function finish(result) {
    if (finished) return;
    finished=true;
    observer.disconnect();
    clearTimeout(timeout);
    clearTimeout(scheduled);
    reply(result);
  }
  async function check() {
    if (finished || checking) return;
    const data=extractUsage(document,diagnostics);
    if (!data) return;
    checking=true;
    try {
      const {email,short,week}=data;
      const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(email));
      const account=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');
      finish({account,short,week});
    } catch {
      finish({error:'email_miss'});
    } finally {
      checking=false;
    }
  }
  function schedule() {
    if (finished || scheduled) return;
    scheduled=setTimeout(()=>{ scheduled=null; check(); },180);
  }
  const observer=new MutationObserver(schedule);
  const timeout=setTimeout(()=>finish({error:diagnostics.code}),18000);
  observer.observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['aria-label']});
  check();
  return true;
});
if (typeof module !== 'undefined') module.exports=extractUsage;
