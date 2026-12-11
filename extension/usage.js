// This isolated script only answers requests from this extension's worker.
function extractUsage(doc) {
  const list = doc.querySelector('ul[aria-label="用量周期"]');
  const accounts = new Set(Array.from(doc.querySelectorAll('a[aria-label]'))
    .map(a => a.getAttribute('aria-label').match(/^(?:Google 账号|Google 帐号|Google Account)[^@]*?([\w.+-]+@[\w.-]+\.[a-z]+)\s*\)?\s*$/i)?.[1]?.toLowerCase())
    .filter(Boolean));
  if (!list || accounts.size !== 1) return null;
  const text = list.innerText.replace(/\s/g,'').replaceAll('：',':').replaceAll('％','%');
  const match = /^当前用量(.+?)每周限额(.+)$/.exec(text);
  if (!match) return null;
  function read(s) {
    const pct = s.match(/已使用(\d{1,3})%/);
    const reset = s.match(/重置时间:((?:\d{1,2}月\d{1,2}日)?\d{1,2}:\d{2})/);
    if (!pct || +pct[1]>100 || !reset || (s.match(/已使用/g)||[]).length!==1) return null;
    return {used:Number(pct[1]),reset:reset[1]};
  }
  const short=read(match[1]), week=read(match[2]);
  return short && week ? {email:[...accounts][0],short,week} : null;
}
if (typeof chrome !== 'undefined') chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  if (sender.id!==chrome.runtime.id || msg!=='quota' || !/^\/(?:u\/\d+\/)?usage\/?$/.test(location.pathname)) return;
  const data=extractUsage(document);
  if (!data) {reply(null);return;}
  const {email,short,week}=data;
  crypto.subtle.digest('SHA-256',new TextEncoder().encode(email)).then(bytes=>{
    const account=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');
    reply({account,short,week});
  });
  return true;
});
if (typeof module !== 'undefined') module.exports=extractUsage;
