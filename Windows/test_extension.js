const assert=require('node:assert/strict');
const read=require('./extension/usage.js');
const list={innerText:'当前用量\ninfo\n已使用 23%\n重置时间：21:00\n每周限额\n重置时间：12月16日20:00\n已使用 52%'};
const user=email=>({getAttribute:()=>'Google 账号： Test Name  \n('+email+')'});
const doc={querySelector:()=>list,querySelectorAll:()=>[user('a@example.org')]};
for (const suffix of [', Google One 会员','，Google One 會員',', Google One member']) {
  const one={getAttribute:()=>'Google 账号： Test Name  \n(a@example.org)'+suffix};
  assert.equal(read({...doc,querySelectorAll:()=>[one]}).email,'a@example.org');
  assert.equal(read({...doc,querySelectorAll:()=>[one,user('b@example.org')]}),null);
}
const ambiguous={getAttribute:()=>'Google 账号： Test (a@example.org), b@example.org, Google One 会员'};
assert.equal(read({...doc,querySelectorAll:()=>[ambiguous]}),null);
const premium={getAttribute:()=>'Google 账号：Test (a@example.org) Pro'};
assert.equal(read({...doc,querySelectorAll:()=>[premium]}).email,'a@example.org');
assert.equal(read({...doc,querySelectorAll:()=>[premium,user('b@example.org')]}),null);
assert.deepEqual(read(doc),{email:'a@example.org',short:{used:23,reset:'21:00'},week:{used:52,reset:'12月16日20:00'}});
assert.equal(read({...doc,querySelectorAll:()=>[user('a@example.org'),user('b@example.org')]}),null);
assert.equal(read({...doc,querySelector:()=>null}),null);
list.innerText=list.innerText.replace('23%','123%');
assert.equal(read(doc),null);
console.log('DOM parser tests passed');
const items = [
  'Usage resets can take time.',
  'Weekly limit\n52% used\nResets on Dec 16, 8:00 PM',
  'Current usage\nUsed: 23%\nResets at 9:00 AM'
];
list.querySelectorAll=()=>items.map(innerText=>({innerText}));
assert.deepEqual(read(doc),{email:'a@example.org',short:{used:23,reset:'09:00'},week:{used:52,reset:'12月16日20:00'}});
items[1]='提示：每周限额 已使用 15％ 重置时间：9:45';
assert.deepEqual(read(doc).week,{used:15,reset:'09:45'});
items.push(items[1]);
assert.equal(read(doc),null);
items.pop();
items[2]='Current usage\n99% remaining\nResets at 9:00 AM';
assert.equal(read(doc),null);
items[1]='Weekly limit\n40% used\nResets 16 Dec, 8 PM';
items[2]='Current usage\n10% used\nResets at 9 PM';
assert.deepEqual(read(doc),{email:'a@example.org',short:{used:10,reset:'21:00'},week:{used:40,reset:'12月16日20:00'}});
items[1]='每周限额 已使用 20% 重置时间：12月16日 下午8:30';
items[2]='当前用量 已使用 5% 重置时间：上午9:05';
assert.deepEqual(read(doc),{email:'a@example.org',short:{used:5,reset:'09:05'},week:{used:20,reset:'12月16日20:30'}});
items[2]='Current usage\n10% used\nResets in 9';
assert.equal(read(doc),null);
console.log('Localized lists and ambiguous data passed');
for (const [text,expected] of [
  ['at 12 AM','00:00'], ['12 pm','12:00'], ['下午12:00','12:00'],
  ['上午12:15','00:15'], ['on 16 December at 8 pm','12月16日20:00'],
  ['Dec. 16, 8:05 AM','12月16日08:05'], ['16 Dec, 20:05','12月16日20:05'],
  ['8:77 PM',null], ['8:30:22',null], ['25:00',null], ['上午9:00 PM',null],
  ['Sept. 1, 9 AM','9月1日09:00'], ['April 31 at 10 AM',null], ['9',null], ['0 AM',null], ['8 PM Resets 9 PM',null]
]) {
  items[2]='Current usage 10% used Resets '+text;
  assert.equal(read(doc)?.short.reset ?? null,expected,text);
}
console.log('Meridiem, calendar and malformed reset tests passed');

// A burst of SPA changes should trigger one deferred read and one hashed reply.
const vm=require('node:vm');
const fs=require('node:fs');
const timers=new Map(), replies=[];
let notify, disconnected=false, reads=0;
const page={...doc,addEventListener(){},querySelectorAll:()=>{reads++;return doc.querySelectorAll();}};
vm.runInNewContext(fs.readFileSync('extension/usage.js','utf8'),{
  document:page,location:{pathname:'/u/1/usage',hash:''},
  chrome:{runtime:{async sendMessage(msg){replies.push(msg);}}},
  MutationObserver:class {
    constructor(fn){notify=fn;}
    observe(){}
    disconnect(){disconnected=true;}
  },
  setTimeout(fn,ms){timers.set(fn,ms);return fn;},
  clearTimeout(fn){timers.delete(fn);},
  TextEncoder, crypto:require('node:crypto').webcrypto
});
(async()=>{
  function runNext() {
    const next=[...timers.keys()].find(fn=>timers.get(fn)===180);
    assert.ok(next);
    timers.delete(next);
    next();
  }
  items[2]='Current usage 10% used Resets at 9 PM';
  notify();notify();notify();
  assert.equal([...timers.values()].filter(ms=>ms===180).length,1);
  runNext();
  items[2]='Current usage 21% used Resets at 9 PM';
  runNext();
  await Promise.resolve();
  assert.equal(replies.length,0);
  runNext();
  runNext();
  for(let i=0;i<50 && !replies.length;i++) await new Promise(resolve=>setTimeout(resolve,10));
  assert.equal(reads,5);
  assert.equal(replies.length,1);
  assert.equal(replies[0].type,'usage-result');
  assert.equal(replies[0].pathname,'/u/1/usage');
  assert.equal(replies[0].data.short.used,21);
  assert.equal(replies[0].data.account,require('node:crypto').createHash('sha256').update('a@example.org').digest('hex'));
  assert.ok(!('email' in replies[0].data));
  assert.ok(disconnected && !timers.size);
  console.log('Page push, stable readings and account digest passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
