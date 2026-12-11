const assert=require('node:assert/strict');
const read=require('./extension/usage.js');
const list={innerText:'当前用量\ninfo\n已使用 23%\n重置时间：21:00\n每周限额\n重置时间：12月16日20:00\n已使用 52%'};
const user=email=>({getAttribute:()=>'Google 账号： Test Name  \n('+email+')'});
const doc={querySelector:()=>list,querySelectorAll:()=>[user('a@example.org')]};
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
console.log('Localized lists and ambiguous data passed');
