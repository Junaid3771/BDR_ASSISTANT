import React,{useState,useEffect,useRef,useId} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

async function api(path,body){const r=await fetch(path,{signal:AbortSignal.timeout(170000),credentials:'include',...(body!==undefined?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});const d=await r.json();if(!r.ok)throw new Error(d.error?.message||'Request failed');return d;}
const prompts=[['Prepare for a call','Help me prepare for a call with a prospect.'],['Draft an email','Help me draft an introductory email.'],['Check whether a company is a good fit','Help me check whether a company fits our ideal customer profile.'],['Update a lead','Help me update a lead’s stage.'],['Check contact permissions','Help me check whether I can email a contact.']];

function CompanyChoice({candidates,selected,pendingId,onSelect,busy}) {
 const selectId=useId();
 const [choice,setChoice]=useState(candidates.some(candidate=>candidate.candidate_ref===selected)?selected:'');
 const [submitted,setSubmitted]=useState(false);
 const candidate=candidates.find(item=>item.candidate_ref===choice);
 const choiceName=candidate?.full_name?`${candidate.name} · ${candidate.full_name}`:candidate?.name;
 return <section className="company-choice" aria-labelledby={`${selectId}-heading`}>
  <h2 id={`${selectId}-heading`}>Choose the company and contact</h2>
  <p>Pick the match for your request. If none fits, send the company website or the contact’s full name.</p>
  <label htmlFor={selectId}>Available companies and contacts</label>
  <select id={selectId} value={choice} onChange={event=>setChoice(event.target.value)} disabled={busy||submitted}>
   <option value="" disabled>Choose a match</option>
   {candidates.map(item=><option key={item.candidate_ref} value={item.candidate_ref}>
    {[item.name,item.full_name].filter(Boolean).join(' · ')}
   </option>)}
  </select>
  {candidate&&<dl>
   <div><dt>Company</dt><dd>{candidate.name}</dd></div>
   <div><dt>Contact</dt><dd>{candidate.full_name||'No contact listed'}</dd></div>
   <div className="choice-detail-wide"><dt>Role</dt><dd>{candidate.title||'Not listed'}</dd></div>
   <div className="choice-detail-wide"><dt>Website domain</dt><dd>{candidate.domain||'Not listed'}</dd></div>
  </dl>}
  {submitted?<p className="choice-submitted" role="status">Selected {choiceName}</p>:<button disabled={busy||!candidate} onClick={async()=>{
   if(await onSelect(pendingId,choice,choiceName))setSubmitted(true);
  }}>Use this company and contact</button>}
 </section>;
}

const activityTypes={email_sent:'Email sent',email_reply:'Email reply',call:'Call',meeting:'Meeting',note:'Note'};
const formatDate=new Intl.DateTimeFormat(undefined,{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
const nonPublicSuffixes=new Set(['example','internal','invalid','local','localhost','test','onion']);
const trackingParameters=new Set(['fbclid','gclid','mc_cid','mc_eid','ref_src']);

function businessDate(value){
 if(!value)return null;
 const date=new Date(value);
 return Number.isNaN(date.getTime())?null:formatDate.format(date);
}

function publicUrl(value){
 if(typeof value!=='string'||value.length>2048||/[\s\\\x00-\x1f\x7f]/.test(value))return null;
 const authority=value.match(/^https?:\/\/([^/?#]+)/i)?.[1];
 if(!authority||authority.includes('@'))return null;
 try{
  const url=new URL(value);
  const host=url.hostname.replace(/\.+$/,'');
  const labels=host.split('.');
  const suffix=labels.at(-1);
  if(url.port||host.length>253||labels.length<2||!/^[a-z][a-z0-9-]+$/.test(suffix)||
   nonPublicSuffixes.has(suffix)||labels.some(label=>!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)))return null;
  return url;
 }catch{return null;}
}

function publicSourceKey(url){
 const host=url.hostname.replace(/^www\./,'').replace(/\.+$/,'');
 const path=url.pathname.replace(/\/+$/,'')||'/';
 const parameters=[...url.searchParams].filter(([key])=>{
  key=key.toLowerCase();
  return !key.startsWith('utm_')&&!trackingParameters.has(key);
 });
 parameters.sort(([a,av],[b,bv])=>a.localeCompare(b)||av.localeCompare(bv));
 return JSON.stringify([host,path,parameters]);
}

function sourceEntry(ref,source){
 if(!source)return null;
 const values=source.data||{};
 const [category,type]=ref.split(':');
 switch(category+':'+type){
  case 'crm:account':
   return {label:'CRM account',title:values.name,fields:[
    ['Company',values.name],['Website domain',values.domain],['Industry',values.industry],
    ['Employees',values.employee_count],['Sales segment',values.segment],
   ]};
  case 'crm:lead':
   return {label:'CRM lead',fields:[
    ['Stage',values.stage],['Sales segment',values.segment],['Last updated',businessDate(values.updated_at)],
    ['Qualification notes',values.icp_fit_notes],
   ]};
  case 'crm:contact':
   return {label:'CRM contact',title:values.full_name,fields:[
    ['Name',values.full_name],['Role',values.title],['Email',values.email],
    ['Do not contact',values.do_not_contact==null?null:values.do_not_contact?'Yes':'No'],
    ['Opted out',values.opted_out==null?null:values.opted_out?'Yes':'No'],
   ]};
  case 'crm:activity': {
   const date=businessDate(values.occurred_at);
   const typeLabel=activityTypes[values.type]||'Activity';
   return {label:[typeLabel,date].filter(Boolean).join(' · '),category:'CRM activity',fields:[
    ['Date',date],['Type',typeLabel],['Summary',values.summary],
   ]};
  }
  case 'crm:task':
   return {label:'CRM task',fields:[
    ['Description',values.description],['Status',({open:'Open',done:'Done'})[values.status]],
    ['Due',values.due_at],
   ]};
  case 'playbook:claims':
  case 'playbook:icp':
   return {label:type==='claims'?'Approved claims':'Qualification criteria',category:'Sales playbook',
    excerpts:typeof values==='string'?[values]:Object.values(values).filter(value=>typeof value==='string')};
  default: {
   const url=category==='web'?publicUrl(source.url):null;
   return url?{label:url.hostname.replace(/^www\./,''),title:values.title||source.label||url.hostname,url,
    fields:[['Published',values.date],['Excerpt',values.snippet]]}:null;
  }
 }
}

function ReplySources({data,children}){
 const panelId=useId();
 const panel=useRef(null);
 const trigger=useRef(null);
 const headings=useRef(new Map());
 const entries=new Map();
 const byRef=new Map();
 const scopedRefs=[...(data.claims||[]),...(data.talking_points||[])].flatMap(item=>item.sources||[]);
 for(const ref of new Set([...scopedRefs,...(data.citations||[])])){
  const entry=sourceEntry(ref,data.sources?.[ref]);
  if(!entry)continue;
  const key=entry.url?publicSourceKey(entry.url):ref;
  byRef.set(ref,key);
  if(!entries.has(key))entries.set(key,{...entry,number:entries.size+1});
 }

 function open(event,key){
  trigger.current=event.currentTarget;
  panel.current.showModal();
  (key?headings.current.get(key):panel.current.querySelector('h2'))?.focus();
 }

 function controls(refs){
  const keys=[...new Set((refs||[]).map(ref=>byRef.get(ref)).filter(Boolean))];
  return keys.map(key=>{
   const entry=entries.get(key);
   return <button type="button" className="citation" key={key} aria-haspopup="dialog" aria-controls={panelId}
    aria-label={`Source ${entry.number}: ${entry.label}${entry.title?`, ${entry.title}`:''}`}
    onClick={event=>open(event,key)}><span aria-hidden="true">{entry.number}</span> {entry.label}</button>;
  });
 }
 const scopedKeys=new Set(scopedRefs.map(ref=>byRef.get(ref)));
 const standalone=(data.citations||[]).filter(ref=>!scopedKeys.has(byRef.get(ref)));
 return <>
  {children(controls)}
  {entries.size>0&&<>
   <div className="sources-bar">
    {controls(standalone)}
    <button type="button" className="sources-toggle" aria-haspopup="dialog" aria-controls={panelId}
     onClick={open}>View all sources ({entries.size})</button>
   </div>
   <dialog className="source-panel" id={panelId} ref={panel} aria-labelledby={`${panelId}-title`}
    onClose={()=>trigger.current?.focus()}>
    <div className="source-panel-header">
     <h2 id={`${panelId}-title`} tabIndex={-1}>Sources</h2>
     <button type="button" className="sources-toggle" onClick={()=>panel.current.close()}>Close</button>
    </div>
    {[...entries].map(([key,entry])=><section className="source-entry" key={key}>
     <h3 tabIndex={-1} ref={node=>{if(node)headings.current.set(key,node);else headings.current.delete(key);}}>
      <span className="source-number" aria-hidden="true">{entry.number}</span> {entry.title||entry.label}
     </h3>
     {entry.category&&<p className="source-category">{entry.category}</p>}
     {entry.url&&<a href={entry.url.href} target="_blank" rel="noopener noreferrer">{entry.url.hostname}<span className="sr-only"> (opens in a new tab)</span></a>}
     {entry.fields&&<dl>{entry.fields.filter(([,value])=>value!=null&&value!=='').map(([label,value])=>
      <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
     {entry.excerpts?.length>0&&<ul>{entry.excerpts.map((excerpt,index)=><li key={index}>{excerpt}</li>)}</ul>}
    </section>)}
   </dialog>
  </>}
 </>;
}

function replyText(text){
 return text?.replace(/\b(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?\b/g,
  (_,date)=>businessDate(date)||date);
}

const changeNames={stage:'Sales stage',note:'Discussion note',task:'Follow-up reminder'};

function reminderTime(value){
 const parts=/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::(\d{2}(?:\.\d+)?))?(Z|[+-]\d{2}:\d{2})$/.exec(value);
 if(!parts)return value;
 const [,date,time,seconds,zone]=parts;
 return `${businessDate(date)||date} at ${time}${seconds&&seconds!=='00'?`:${seconds}`:''} (UTC${zone==='Z'||zone==='+00:00'?'':zone})`;
}

function ChangeDetails({action,payload,currentStage}){
 if(action==='stage')return <p>{currentStage?<>{currentStage} <span aria-hidden="true">→</span><span className="sr-only"> to </span> </>:null}<strong>{payload.stage}</strong></p>;
 if(action==='note')return <p className="prewrap">{payload.summary}</p>;
 if(action==='task')return <><p className="prewrap">{payload.description}</p><p>Due {reminderTime(payload.due_at)}</p></>;
 return null;
}

function ChangeCard({data,onConfirm,onEdit,busy}){
 const id=useId();
 const editButton=useRef(null);
 const [edits,setEdits]=useState(null);
 const [submitted,setSubmitted]=useState(false);
 const review=data.review;
 const active=review&&data.proposal_active!==false&&!submitted;

 function startEdit(){
  setEdits(data.operations.map(({action,payload})=>{
   if(action!=='task')return {action,...payload};
   const match=/^(.*?)(Z|[+-]\d{2}:\d{2})$/.exec(payload.due_at);
   return {action,description:payload.description,
    due:match?.[1].replace(' ','T')||'',zone:match?.[2]==='Z'?'+00:00':(match?.[2]||'')};
  }));
 }
 function update(index,key,value){
  setEdits(previous=>previous.map((edit,i)=>i===index?{...edit,[key]:value}:edit));
 }
 async function save(event){
  event.preventDefault();
  const changes=edits.map(edit=>{
   if(edit.action!=='task')return edit;
   const {action,description,due,zone}=edit;
   return {action,description,due_at:due+zone};
  });
  if(await onEdit(data.proposal_id,changes)){setSubmitted(true);setEdits(null)}
 }

 return <section className="write-card" aria-labelledby={`${id}-title`}>
  <h3 id={`${id}-title`}>Review changes</h3>
  {review&&<div className="change-target">
   <strong>{review.company}</strong>
   {review.contact&&<span>{review.contact}{review.contact_title&&` · ${review.contact_title}`}</span>}
  </div>}
  {active&&edits?<form onSubmit={save} className="change-form">
   {edits.map((edit,i)=><fieldset key={edit.action}>
    <legend>{changeNames[edit.action]}</legend>
    {edit.action==='stage'&&<label>New sales stage
     <select autoFocus={i===0} value={edit.stage} onChange={e=>update(i,'stage',e.target.value)}>
      {review.stage_options.map(stage=><option key={stage}>{stage}</option>)}
     </select>
    </label>}
    {edit.action==='note'&&<label>Note to save
     <textarea autoFocus={i===0} required maxLength={4000} rows={4} value={edit.summary} onChange={e=>update(i,'summary',e.target.value)}/>
    </label>}
    {edit.action==='task'&&<>
     <label>Reminder description
      <textarea autoFocus={i===0} required maxLength={2000} rows={2} value={edit.description} onChange={e=>update(i,'description',e.target.value)}/>
     </label>
     <div className="reminder-fields">
      <label>Due date and time<input required type="datetime-local" step="any" value={edit.due} onChange={e=>update(i,'due',e.target.value)}/></label>
      <label>Time zone (UTC offset)<input required pattern={'[+\\-](?:[01][0-9]|2[0-3]):[0-5][0-9]'} placeholder="+05:30" value={edit.zone} onChange={e=>update(i,'zone',e.target.value)}/></label>
     </div>
    </>}
   </fieldset>)}
   <div className="buttons">
    <button type="submit" disabled={busy}>Review edited changes</button>
    <button type="button" className="secondary" disabled={busy} onClick={()=>{setEdits(null);requestAnimationFrame(()=>editButton.current?.focus())}}>Back</button>
   </div>
  </form>:<>
   {data.operations.map(({action,payload},i)=><div className="change-detail" key={i}>
    <strong>{changeNames[action]}</strong>
    <ChangeDetails action={action} payload={payload} currentStage={review?.current_stage}/>
    {action==='stage'&&payload.stage==='Meeting Booked'&&<small>This changes the sales stage. It does not create a calendar event.</small>}
    {action==='task'&&<small>This creates an internal reminder.</small>}
   </div>)}
   {active?<div className="buttons">
    <button ref={editButton} className="secondary" disabled={busy} onClick={startEdit}>Edit</button>
    <button className="secondary" disabled={busy} onClick={async()=>{if(await onConfirm(data.proposal_id,false))setSubmitted(true)}}>Cancel</button>
    <button disabled={busy} onClick={async()=>{if(await onConfirm(data.proposal_id,true))setSubmitted(true)}}>Confirm</button>
   </div>:data.proposal_retry?<div className="buttons">
    <button disabled={busy} onClick={()=>onConfirm(data.proposal_id,true)}>Retry saving these changes</button>
   </div>:<p className="change-status">{review?'This proposal is no longer active.':'Request this change again to review it in the current card.'}</p>}
  </>}
 </section>;
}

function Reply({data,onSelect,onConfirm,onEdit,busy}){
 const choosingCompany=data.kind==='target_confirmation';
 const warnings=[...new Set((data.warnings||[]).map(warning=>
  /synthetic \.example domain/i.test(warning)?'The company website listed in the CRM could not be used to verify public results.':warning))];
 return <article className={'reply '+(data.kind==='refusal'||data.kind==='error'?'notice':'')}>
 <div className="reply-meta"><span className="assistant-label">Assistant</span></div>
 {!choosingCompany&&data.title&&<h2>{data.title}</h2>}{!choosingCompany&&data.text&&<p className="prewrap">{replyText(data.text)}</p>}
 <ReplySources data={data}>{controls=><>
  {data.claims?.map((claim,index)=><div key={index} className="claim"><p>{replyText(claim.text)}{' '}{controls(claim.sources)}</p></div>)}
  {data.talking_points?.length>0&&<><h3>Talking points</h3>{data.talking_points.map((point,index)=><div className="claim" key={index}><p>{replyText(point.text)}{' '}{controls(point.sources)}</p></div>)}</>}
  {data.open_questions?.length>0&&<><h3>Questions to explore</h3><ul>{data.open_questions.map((q,i)=><li key={i}>{q}</li>)}</ul></>}
 </>}</ReplySources>
 {choosingCompany&&<CompanyChoice candidates={data.candidates||[]} selected={data.selected} pendingId={data.pending_id} onSelect={onSelect} busy={busy}/>}
 {data.kind==='write_confirmation'&&<ChangeCard data={data} busy={busy} onConfirm={onConfirm} onEdit={onEdit}/>}
 {data.outcomes?.map((o,i)=><div key={i} className="outcome"><strong>{changeNames[o.operation.action]} · {o.status==='ok'?'Saved':'Could not save'}</strong>
  {o.status==='ok'?<ChangeDetails action={o.operation.action} payload={o.operation.payload}/>:<p>{o.message}</p>}
 </div>)}
 {data.kind==='partial'&&data.retryable!==false&&data.proposal_active!==false&&<button disabled={busy} onClick={()=>onConfirm(data.proposal_id,true)}>Retry saving these changes</button>}
 {warnings.length>0&&<div className="warnings"><b>Notes</b>{warnings.map(warning=><p key={warning}>{warning}</p>)}</div>}
 {data.trace_url&&<a className="help" href={data.trace_url} target="_blank" rel="noreferrer">View this turn's trace ↗</a>}
 </article>}

function App(){const [rep,setRep]=useState(null),[username,setUsername]=useState(''),[password,setPassword]=useState(''),[convs,setConvs]=useState([]),[cid,setCid]=useState(null),[messages,setMessages]=useState([]),[text,setText]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[mode]=useState('live');const thread=useRef(null);
 useEffect(()=>{api('/auth/me').then(setRep).catch(()=>{})},[]);
 useEffect(()=>{if(rep){api('/conversations').then(setConvs).catch(e=>setError(e.message))}},[rep]);
 useEffect(()=>{
  const scrollport=thread.current;
  if(scrollport)scrollport.scrollTo({top:scrollport.scrollHeight});
 },[messages,busy]);
 async function login(e){e.preventDefault();setError('');try{const d=await api('/auth/login',{username,password});setRep(d.rep);setPassword('')}catch(e){setError(e.message)}}
 async function open(c){if(busy)return;setCid(c.id);setError('');try{setMessages(await api('/conversations/'+c.id+'/messages'))}catch(e){setError(e.message)}}
 async function perform(path,body,label){
  if(busy)return false;
  const requestId=crypto.randomUUID();
  setBusy(true);setError('');
  try{
   let id=cid;
   if(!id){const c=await api('/conversations',{});id=c.id;setCid(id)}
   setMessages(m=>[...m,{id:requestId,role:'user',content:{text:label}}]);
   const reply=await api('/conversations/'+id+'/'+path,{...body,request_id:requestId});
   if(path==='confirm'||path==='edit-proposal'||reply.kind==='write_confirmation'||messages.some(m=>m.content.proposal_active)){
    try{setMessages(await api('/conversations/'+id+'/messages'))}
    catch{setMessages(m=>[...m,{id:crypto.randomUUID(),role:'assistant',content:reply}])}
   }else setMessages(m=>[...m,{id:crypto.randomUUID(),role:'assistant',content:reply}]);
   try{setConvs(await api('/conversations'))}catch(e){setError(e.message)}
   return reply.kind!=='error'&&reply.kind!=='refusal';
  }catch(e){
   if(path!=='messages')setMessages(m=>m.filter(message=>message.id!==requestId));
   setError(e.message);
   return false;
  }finally{setBusy(false)}
 }
 async function send(e){e.preventDefault();if(!text.trim()||busy)return;const q=text;setText('');await perform('messages',{message:q,mode},q)}
 if(!rep)return <main className="login-page">
  <section className="login-story"><h1>Sales assistant</h1><p>Prepare for calls, draft outreach, and keep your sales records up to date.</p></section>
  <section className="login-form"><h2>Sign in</h2><form onSubmit={login}>
   <label>Username<input autoComplete="username" value={username} onChange={e=>setUsername(e.target.value)} required/></label>
   <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} required/></label>
   <button>Sign in</button>
  </form>{error&&<p className="error" role="alert">{error}</p>}</section>
 </main>;
 return <div className="shell">
  <aside>
   <div className="brand">Sales assistant</div>
   <button className="new-chat" disabled={busy} onClick={()=>{setCid(null);setMessages([]);setText('');setError('')}}>New chat</button>
   <nav aria-label="Chat history"><span className="eyebrow">Chat history</span>{convs.map(c=><button key={c.id} className={cid===c.id?'active':''} aria-current={cid===c.id?'true':undefined} disabled={busy} onClick={()=>open(c)}>{c.title}</button>)}</nav>
   <div className="profile"><div className="avatar" aria-hidden="true">{rep.name.split(' ').map(x=>x[0]).join('')}</div><strong>{rep.name}</strong></div>
   <button className="logout" onClick={async()=>{await api('/auth/logout',{});setRep(null);setMessages([]);setCid(null)}}>Sign out</button>
  </aside>
  <main className="workspace">
   <header><h2>{convs.find(conversation=>conversation.id===cid)?.title||'New chat'}</h2></header>
   <section className="thread" aria-label="Chat messages" ref={thread}>
    {!messages.length&&<div className="welcome"><h1>How can I help?</h1><p>Choose an example or ask a sales question.</p><div className="prompt-grid">{prompts.map(([label,prompt])=><button key={label} onClick={()=>setText(prompt)}>{label}</button>)}</div></div>}
    {messages.map(m=>m.role==='user'?<div className="user-message" key={m.id}>{m.content.text}</div>:<Reply key={m.id} data={m.content} busy={busy} onSelect={(p,c,label)=>perform('select',{pending_id:p,candidate_ref:c},`Use ${label}`)} onConfirm={(p,c)=>perform('confirm',{proposal_id:p,confirm:c},c?'Confirm changes':'Cancel changes')} onEdit={(p,changes)=>perform('edit-proposal',{proposal_id:p,changes},'Review edited changes')}/>)}
    {busy&&<div className="working" role="status"><span className="pulse"/> Working on your request…</div>}
    {error&&<p className="error" role="alert">{error}</p>}
   </section>
   <footer><form className="composer" onSubmit={send}><textarea aria-label="Message" placeholder="Ask about a company, contact, or sales next step…" value={text} onChange={e=>setText(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send(e)}}}/><button disabled={busy||!text.trim()}>Send</button></form></footer>
  </main>
 </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
