import {chromium} from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
const root=path.resolve('..');
fs.mkdirSync(path.join(root,'eval_reports'),{recursive:true});
const env=Object.fromEntries(fs.readFileSync(path.join(root,'.env'),'utf8').split(/\r?\n/).filter(l=>/^[A-Za-z_][A-Za-z0-9_]*=/.test(l)).map(l=>{const i=l.indexOf('=');return [l.slice(0,i),l.slice(i+1).trim().replace(/^[\'"]|[\'"]$/g,'')]}));
const browser=await chromium.launch({channel:'msedge',headless:true});const turns=[];
try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://localhost:5173',{waitUntil:'networkidle'});
 await page.getByLabel('Username',{exact:true}).fill('miguel');await page.getByLabel('Password',{exact:true}).fill(env.BDR_PASSWORD_R2);
 await page.getByRole('button',{name:'Sign in',exact:true}).click();await page.getByRole('button',{name:'Sign out'}).waitFor();
 async function capture(suffix,action){const waiting=page.waitForResponse(r=>r.url().endsWith(suffix)&&r.request().method()==='POST',{timeout:170000});await action();const response=await waiting;const data=await response.json();turns.push(data);return data;}
 const question='What should I know about Northwind Traders before my first call with their VP of Operations?';
 await page.getByLabel('Message',{exact:true}).fill(question);
 const card=await capture('/messages',()=>page.getByRole('button',{name:'Send',exact:true}).click());
 if(card.kind!=='target_confirmation')throw new Error('Expected target card: '+(card.code||card.kind));
 const picker=page.getByRole('combobox',{name:'Available companies and contacts'});
 await picker.selectOption({label:'Northwind Traders · Priya Shah'});
 const answer=await capture('/select',()=>page.getByRole('button',{name:'Use this company and contact',exact:true}).click());
 if(answer.kind!=='answer')throw new Error('Expected researched answer: '+(answer.code||answer.kind));
 await page.getByText(answer.title,{exact:true}).waitFor();
 await page.screenshot({path:path.join(root,'.cache','ui','live-research-final.png'),fullPage:true});
 await page.getByLabel('Message',{exact:true}).fill('What outcome would make a pilot useful?');
 const follow=await capture('/messages',()=>page.getByRole('button',{name:'Send',exact:true}).click());
 if(!['conversation','answer'].includes(follow.kind))throw new Error('Expected relevant follow-up: '+(follow.code||follow.kind));
 if(errors.length)throw new Error('Browser JavaScript errors');
 const ids=turns.map(t=>t.trace_id);if(new Set(ids).size!==3||ids.some(x=>!x))throw new Error('Distinct trace IDs missing');
 const report={passed:true,real_login:true,real_gemini:true,real_crm:true,target_confirmed:true,research:true,followup:true,distinct_trace_per_turn:true,javascript_errors:errors.length,turns};
 fs.writeFileSync(path.join(root,'eval_reports','browser-live-latest.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({passed:true,research:true,followup:true,trace_ids:ids}));
}catch(error){fs.writeFileSync(path.join(root,'eval_reports','browser-live-latest.json'),JSON.stringify({passed:false,error:error.message,turns},null,2));throw error}
finally{await browser.close()}
