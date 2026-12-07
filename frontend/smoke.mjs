import {chromium} from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
const root=path.resolve('..');
fs.mkdirSync(path.join(root,'eval_reports'),{recursive:true});
const env=Object.fromEntries(fs.readFileSync(path.join(root,'.env'),'utf8').split(/\r?\n/).filter(l=>/^[A-Za-z_][A-Za-z0-9_]*=/.test(l)).map(l=>{const i=l.indexOf('=');return [l.slice(0,i),l.slice(i+1).trim().replace(/^[\'"]|[\'"]$/g,'')]}));
const dir=path.join(root,'.cache','ui');fs.mkdirSync(dir,{recursive:true});
const browser=await chromium.launch({channel:'msedge',headless:true});
try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://localhost:5173',{waitUntil:'networkidle'});
 if(await page.getByRole('combobox').count())throw new Error('Unexpected login dropdown');
 const logins=[];
 for(const [user,key] of [['dana','BDR_PASSWORD_R1'],['miguel','BDR_PASSWORD_R2'],['lena','BDR_PASSWORD_R3']]){
  await page.getByLabel('Username',{exact:true}).fill(user);
  await page.getByLabel('Password',{exact:true}).fill(env[key]);
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByRole('button',{name:'Sign out'}).waitFor();logins.push(user);
  await page.getByRole('button',{name:'Sign out'}).click();
 }
 await page.screenshot({path:path.join(dir,'login-final.png'),fullPage:true});
 await page.getByLabel('Username',{exact:true}).fill('miguel');
 await page.getByLabel('Password',{exact:true}).fill(env.BDR_PASSWORD_R2);
 await page.getByRole('button',{name:'Sign in',exact:true}).click();
 await page.getByRole('button',{name:'Sign out'}).waitFor();
 const copy=await page.locator('body').innerText();
 for(const forbidden of ['Demo mode','Demo ?','Live Gemini needs','Web search key missing','Assignment_BDA'])if(copy.includes(forbidden))throw new Error('Obsolete UI copy');
 await page.screenshot({path:path.join(dir,'workspace-final.png'),fullPage:true});
 // UI rendering fixture only. Real backend auth above; provider is not claimed tested here.
 const submitted=[];
 await page.route('**/conversations/*/messages',async route=>{
  if(route.request().method()!=='POST')return route.continue();
  const body=route.request().postDataJSON();submitted.push(body);
  if(body.mode!=='live'||!body.request_id)throw new Error('Missing live mode or request ID');
  await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({kind:'conversation',text:'UI rendering fixture: I can help with research and outreach.'})});
 });
 await page.getByLabel('Message',{exact:true}).fill('Who are you?');
 await page.getByRole('button',{name:'Send',exact:true}).click();
 await page.getByText('UI rendering fixture: I can help with research and outreach.').waitFor();
 if(await page.getByRole('combobox',{name:'Available companies and contacts'}).count())throw new Error('Unexpected company and contact picker');
 await page.setViewportSize({width:390,height:844});
 if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw new Error('Mobile horizontal overflow');
 if(errors.length)throw new Error('Browser JavaScript errors: '+errors.length);
 const result={real_logins:logins,typed_username:true,obsolete_copy_removed:true,chat_rendering_fixture:true,live_submission_with_request_id:submitted.length===1,mobile_no_overflow:true,javascript_errors:errors.length,live_provider_tested:false};
 fs.writeFileSync(path.join(root,'eval_reports','browser-latest.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
}finally{await browser.close()}
