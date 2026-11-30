import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import readline from 'node:readline';
import {Writable} from 'node:stream';
import assert from 'node:assert/strict';
import {CognitoUserPool,CognitoUser,AuthenticationDetails} from 'amazon-cognito-identity-js';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const config=JSON.parse(fs.readFileSync(path.join(root,'.local','deployment.json'),'utf8'));
const out=config.outputs;
const pool=new CognitoUserPool({UserPoolId:out.UserPoolId,ClientId:out.UserPoolClientId});
const results=[];
function secret(prompt){
  if(!process.stdin.isTTY) throw new Error('Use an interactive terminal to enter passwords privately.');
  return new Promise(resolve=>{
    const hidden=new Writable({write(_chunk,_encoding,callback){callback();}});
    const rl=readline.createInterface({input:process.stdin,output:hidden,terminal:true});
    process.stdout.write(prompt);
    rl.question('',answer=>{rl.close();process.stdout.write('\n');resolve(answer);});
  });
}
// seed.py --generate stores passwords here (git-ignored); otherwise prompt privately.
const accountsFile=path.join(root,'.local','demo-accounts.json');
const stored=fs.existsSync(accountsFile)?JSON.parse(fs.readFileSync(accountsFile,'utf8')):{};
async function signin(username){
  const password=stored[username]??await secret(`Password for ${username}: `);
  const user=new CognitoUser({Username:username,Pool:pool});
  return new Promise((resolve,reject)=>user.authenticateUser(new AuthenticationDetails({Username:username,Password:password}),{
    onSuccess:session=>{const value=session.getAccessToken().getJwtToken();user.signOut();resolve(value);},
    onFailure:()=>reject(new Error(`Sign-in failed for ${username}; no password/token was logged.`)),
    newPasswordRequired:()=>reject(new Error('Finish seed.py before smoke testing.'))
  }));
}
async function call(token,method,route,body,key){
  const response=await fetch(out.ApiUrl+route,{method,headers:{'Content-Type':'application/json',
    ...(token?{Authorization:'Bearer '+token}:{}),...(key?{'Idempotency-Key':key}:{})},
    body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(25000)});
  return {status:response.status,data:await response.json().catch(()=>({}))};
}
function check(name,fn){fn();results.push({name,passed:true});console.log('PASS',name);}
try{
  console.log('Testing actual API:',out.ApiUrl);
  console.log('This creates synthetic demo records; it does not delete data.');
  const a=await signin('customer-a'),b=await signin('customer-b'),staff=await signin('support-agent');
  const anon=await call(null,'GET','/me');
  check('Anonymous request rejected',()=>assert.equal(anon.status,401));
  const profile=await call(a,'GET','/me');
  check('Customer profile resolved',()=>{assert.equal(profile.status,200);assert.equal(profile.data.role,'CUSTOMER');});
  const key=crypto.randomUUID();
  const payload={title:'Workshop smoke: printer offline',description:'Synthetic acceptance-test record. No real customer data.',category:'PRINTER',companyId:'forged-company',role:'STAFF'};
  const created=await call(a,'POST','/tickets',payload,key);
  check('Create uses trusted company',()=>{assert.equal(created.status,201);assert.equal(created.data.companyId,profile.data.companyId);});
  const id=created.data.ticketId;
  const again=await call(a,'POST','/tickets',payload,key);
  check('Idempotent retry',()=>{assert.equal(again.status,200);assert.equal(again.data.ticketId,id);});
  const conflict=await call(a,'POST','/tickets',{...payload,title:'Changed payload'},key);
  check('Idempotency payload conflict',()=>assert.equal(conflict.status,409));
  const foreign=await call(b,'GET','/tickets/'+id);
  check('Cross-company detail rejected',()=>assert.equal(foreign.status,404));
  const foreignComment=await call(b,'POST',`/tickets/${id}/comments`,{message:'Should not be stored'});
  check('Cross-company comment rejected',()=>assert.equal(foreignComment.status,404));
  const denied=await call(a,'PATCH',`/tickets/${id}/status`,{status:'IN_PROGRESS',version:1});
  check('Customer cannot change status',()=>assert.equal(denied.status,403));
  const updated=await call(staff,'PATCH',`/tickets/${id}/status`,{status:'IN_PROGRESS',version:1});
  check('Staff starts work',()=>assert.equal(updated.status,200));
  const stale=await call(staff,'PATCH',`/tickets/${id}/status`,{status:'RESOLVED',version:1});
  check('Stale version rejected',()=>assert.equal(stale.status,409));
  const comment=await call(staff,'POST',`/tickets/${id}/comments`,{message:'Synthetic test: network connection checked.'});
  check('Staff response persisted',()=>assert.equal(comment.status,201));
  const final=await call(staff,'PATCH',`/tickets/${id}/status`,{status:'RESOLVED',version:2});
  check('Staff resolves ticket',()=>assert.equal(final.status,200));
  const detail=await call(a,'GET','/tickets/'+id);
  check('Customer sees persisted resolution and history',()=>{assert.equal(detail.status,200);assert.equal(detail.data.ticket.status,'RESOLVED');assert.equal(detail.data.events.length,3);});
  const invalid=await call(a,'POST','/tickets',{...payload,title:''},crypto.randomUUID());
  check('Server rejects blank title',()=>assert.equal(invalid.status,400));
  const bProfile=await call(b,'GET','/me');
  check('Second tenant is distinct',()=>{assert.equal(bProfile.status,200);assert.notEqual(bProfile.data.companyId,profile.data.companyId);});
  const bCreated=await call(b,'POST','/tickets',{title:'Workshop smoke: company B network',description:'Synthetic isolation control record.',category:'NETWORK'},crypto.randomUUID());
  check('Second tenant control ticket created',()=>assert.equal(bCreated.status,201));
  let bItems=[];
  // GSIs are eventually consistent. Retry bounded reads until the known own
  // record appears; never accept an empty list as proof of tenant isolation.
  for(let attempt=0;attempt<8;attempt++){
    bItems=[];
    let cursor=null;
    do {
      const page=await call(b,'GET','/tickets?limit=50'+(cursor?'&cursor='+encodeURIComponent(cursor):''));
      assert.equal(page.status,200);
      bItems.push(...page.data.items);
      cursor=page.data.cursor;
    }while(cursor);
    if(bItems.some(x=>x.ticketId===bCreated.data.ticketId)) break;
    await new Promise(resolve=>setTimeout(resolve,500));
  }
  check('Complete second-tenant list contains own ticket and no foreign data',()=>{
    assert.ok(bItems.some(x=>x.ticketId===bCreated.data.ticketId));
    assert.ok(bItems.every(x=>x.companyId===bProfile.data.companyId&&x.ticketId!==id));
  });
  const website=await fetch(out.WebsiteUrl,{signal:AbortSignal.timeout(25000)});
  check('HTTPS frontend responds',()=>{assert.equal(website.status,200);assert.match(website.headers.get('content-type')||'',/text\/html/);});
  const direct=await fetch(out.WebsiteUrl+'/tickets/'+id,{signal:AbortSignal.timeout(25000)});
  check('SPA direct route serves frontend',()=>{assert.equal(direct.status,200);assert.match(direct.headers.get('content-type')||'',/text\/html/);});
  fs.writeFileSync(path.join(root,'.local','smoke-results.json'),JSON.stringify({testedAt:new Date().toISOString(),website:out.WebsiteUrl,ticketId:id,results},null,2));
  console.log(`${results.length} checks passed. Complete the browser workflow and screenshots separately.`);
}catch(error){
  console.error('FAILED:',error.message);
  fs.writeFileSync(path.join(root,'.local','smoke-results.json'),JSON.stringify({testedAt:new Date().toISOString(),results,failed:true},null,2));
  process.exitCode=1;
}
