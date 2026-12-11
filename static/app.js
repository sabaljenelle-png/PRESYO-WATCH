const $=selector=>document.querySelector(selector),escapeHTML=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let csrf='',user=null,catalog={markets:[],commodities:[]},offset=0,total=0,currentRows=[],toastTimer,pricesVersion=0;
const peso=value=>new Intl.NumberFormat('en-PH',{style:'currency',currency:'PHP'}).format(Number(value));
document.querySelectorAll('.filter-bar select[name="commodity"], .filter-bar input[name="week"]').forEach(control=>control.addEventListener('change',()=>control.form.requestSubmit()));
function toast(message){const node=$('#toast');if(!node)return;node.textContent=message;node.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>node.classList.remove('show'),5500);}
async function api(path,data,method){const response=await fetch('/api'+path,{method:method||(data?'POST':'GET'),headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:data?JSON.stringify(data):undefined});if(response.status===204)return null;const body=await response.json();if(!response.ok)throw new Error(body.error||'The request could not be completed.');return body;}
document.querySelectorAll('[data-menu]').forEach(button=>button.onclick=()=>{$('#sidebar').classList.toggle('open');$('#scrim').classList.toggle('open');});if($('#scrim'))$('#scrim').onclick=()=>{$('#sidebar').classList.remove('open');$('#scrim').classList.remove('open');};
document.querySelectorAll('[data-account]').forEach(button=>button.onclick=()=>{$('[name=email]').value=button.dataset.account+'01@example.test';$('[name=password]').value='StudyOnly!2026';});
if($('#load-exchange'))$('#load-exchange').onclick=async function(){this.disabled=true;$('#exchange-result').textContent='Loading reference rate…';try{const data=await api('/exchange?currency='+$('#currency').value);$('#exchange-result').textContent=`₱1 = ${Number(data.rate).toFixed(5)} ${data.currency} · ${data.date}. ${data.note}`;}catch(error){$('#exchange-result').textContent=error.message;}finally{this.disabled=false;}};
function openEditor(title,body){$('#editor-title').textContent=title;$('#editor-content').innerHTML=body;if(!$('#editor').open)$('#editor').showModal();}
if($('[data-close]'))$('[data-close]').onclick=()=>$('#editor').close();
function priceForm(row=null){openEditor(row?'Edit draft observation':'A new weekly observation',$('#price-form-template').innerHTML);const form=$('#price-form');if(row){form.elements.observation_id.value=row.id;form.elements.market_id.value=row.market_id;form.elements.commodity_id.value=row.commodity_id;form.elements.week.value=row.week;form.elements.price.value=(row.price_cents/100).toFixed(2);}updateHint();form.elements.commodity_id.onchange=updateHint;}
function updateHint(){const c=catalog.commodities.find(c=>c.id===$('#price-form').elements.commodity_id.value);$('#ceiling-hint').textContent=`Catalog unit: ${c.unit}. Configured study ceiling: ${peso(c.ceiling_cents/100)} / ${c.unit}.` ;}
let importRun=new URLSearchParams(location.search).get('run')||'',searchTimer;
const priceFilters=[['q','#filter-search'],['commodity_id','#filter-commodity'],['week','#filter-week'],['market_id','#filter-market'],['status','#filter-status']];
function syncFilterUrl(){const query=new URLSearchParams();for(const [key,id] of priceFilters)if($(id)?.value)query.set(key,$(id).value);if(importRun)query.set('run',importRun);history.replaceState({},'',location.pathname+(query.size?'?'+query:''));}
async function loadPrices(){
 const version=++pricesVersion,pageOffset=offset,query=new URLSearchParams({limit:12,offset:pageOffset});
 for(const [key,id] of priceFilters)if($(id)?.value)query.set(key,$(id).value);if(importRun)query.set('run',importRun);
 const result=await api('/prices?'+query);if(version!==pricesVersion)return;
 const week=$('#filter-week'),selected=week.value,choices=result.weeks||[];
 week.replaceChildren(new Option('All weeks',''),...choices.map(value=>new Option(value,value)));if(selected&&!choices.includes(selected))week.add(new Option(selected,selected));week.value=selected;
 $('#import-filter-note').hidden=!importRun;
 currentRows=result.items;total=result.total;$('#price-total').textContent=total+' matching observations';$('#page-position').textContent=total?`${pageOffset+1}–${Math.min(pageOffset+12,total)} of ${total}`:'No observations';$('#previous-page').disabled=pageOffset===0;$('#next-page').disabled=pageOffset+12>=total;
 $('#price-rows').innerHTML=result.items.map(r=>`<tr><td><strong>${escapeHTML(r.commodity_name)}</strong><small>${escapeHTML(r.week)}</small></td><td>${escapeHTML(r.market_name)}</td><td><b>${peso(r.price_cents/100)}</b><small>per ${escapeHTML(r.unit)}</small></td><td>${peso(r.ceiling_cents/100)}</td><td><span class="status ${r.status}">${r.status}</span></td><td>${r.status==='draft'?`<button class="row-action" data-edit="${r.id}">Edit</button><button class="row-action danger" data-remove="${r.id}">Delete draft</button>${user.role==='monitor'?`<button class="row-action" data-publish="${r.id}">Publish</button>`:''}`:user.role==='monitor'?`<button class="row-action" data-retract="${r.id}">Retract</button>`:''}</td></tr>`).join('')||'<tr><td colspan="6" class="empty">No observations match these filters. Try Clear filters.</td></tr>';
}
async function filterPrices(){clearTimeout(searchTimer);offset=0;syncFilterUrl();try{await loadPrices();}catch(error){toast(error.message);}}
document.querySelectorAll('#filter-week, #filter-market, #filter-status, #filter-commodity').forEach(control=>control.addEventListener('change',filterPrices));
if($('#filter-search'))$('#filter-search').addEventListener('input',()=>{clearTimeout(searchTimer);pricesVersion++;searchTimer=setTimeout(filterPrices,250);});
if($('#clear-price-filters'))$('#clear-price-filters').onclick=()=>{for(const [,id] of priceFilters)$(id).value='';importRun='';filterPrices();};
function showImportedLink(run){const link=$('#view-imported-drafts');if(!link)return;link.hidden=run?.status!=='done';const exact=run?.id&&run?.summary?.imported_ids?.length;link.href='/workspace?status=draft'+(exact?'&run='+encodeURIComponent(run.id):'');link.textContent=exact?'View imported drafts':'View draft observations';}
document.addEventListener('input',event=>{const form=event.target.closest('[data-catalog]');if(form)form.dataset.unsaved='1';});
function showCatalog(){if(!$('#catalog-rows'))return;$('#catalog-rows').innerHTML=catalog.commodities.map(c=>`<form class="catalog-row" data-catalog="${c.id}"><strong>${escapeHTML(c.name)} <small class="hint-unit">/ ${escapeHTML(c.unit)}</small></strong><label class="field"><span>Configured ceiling (PHP)</span><input type="number" name="ceiling" min="0.01" max="100000" step="0.01" value="${(c.ceiling_cents/100).toFixed(2)}" required></label><label class="field"><span>Increase alert (%)</span><input type="number" name="alert_pct" min="1" max="100" step="0.1" value="${c.alert_pct}" required></label><button class="btn">Save reference</button></form>`).join('');}
async function loadRuns(){if(!$('#pipeline-rows'))return;const [run]=await api('/pipeline/runs');showImportedLink(run);$('#pipeline-status').textContent=run?.status||'No runs';$('#pipeline-rows').innerHTML=run?run.stages.map(s=>`<tr><td><strong>${escapeHTML(s.name)}</strong></td><td>${escapeHTML(s.status)}</td><td>${s.records_in}</td><td>${s.records_out}</td><td>${s.milliseconds}</td></tr>`).join(''):'<tr><td colspan="5" class="empty">No pipeline runs yet.</td></tr>';$('#pipeline-details').textContent=run?JSON.stringify({summary:run.summary,rejected:run.rejected,error:run.stages.find(s=>s.error)?.error},null,2):'';}
document.addEventListener('click',async event=>{const button=event.target.closest('button');if(!button)return;try{
 if(button.id==='new-price')priceForm();
 if(button.id==='previous-page'){offset=Math.max(0,offset-12);await loadPrices();}
 if(button.id==='next-page'){offset+=12;await loadPrices();}
 if(button.dataset.edit)priceForm(currentRows.find(r=>r.id===button.dataset.edit));
 if(button.dataset.remove)openEditor('Delete this draft?',`<p class="fine-print">Only unpublished drafts can be deleted. The action remains in the audit log.</p><button class="btn danger" data-confirm-remove="${button.dataset.remove}">Confirm deletion</button>`);
 if(button.dataset.confirmRemove){await api('/prices/'+button.dataset.confirmRemove,null,'DELETE');$('#editor').close();await loadPrices();toast('Draft deleted.');}
 if(button.dataset.publish){button.disabled=true;await api('/prices/'+button.dataset.publish+'/publish',{});await loadPrices();toast('Observation published; public statistics and alerts updated.');}
 if(button.dataset.retract){button.disabled=true;await api('/prices/'+button.dataset.retract+'/retract',{});await loadPrices();toast('Observation returned to draft. Public statistics and alerts updated.');}
 if(button.id==='run-pipeline'){const file=$('#csv-file').files[0];if(!file)throw Error('Choose a CSV first.');if(file.size>400000)throw Error('Use a CSV smaller than 400 KB.');button.disabled=true;$('#view-imported-drafts').hidden=true;$('#pipeline-message').textContent='Running stages…';try{const report=await api('/pipeline/import',{rows:await file.text()});$('#pipeline-message').textContent=`Imported ${report.summary.imported} drafts. Monitor review is required.`;}finally{await loadRuns();button.disabled=false;}}
 }catch(error){if($('#pipeline-message')&&button.id==='run-pipeline')$('#pipeline-message').textContent=error.message;else toast(error.message);button.disabled=false;}});
document.addEventListener('submit',async event=>{const form=event.target;if(form.id!=='price-form'&&!form.dataset.catalog)return;event.preventDefault();const button=form.querySelector('button');button.disabled=true;try{const data=Object.fromEntries(new FormData(form));if(form.id==='price-form'){const id=data.observation_id;delete data.observation_id;data.unit=catalog.commodities.find(c=>c.id===data.commodity_id).unit;await api('/prices'+(id?'/'+id:''),data,id?'PUT':'POST');$('#editor').close();await loadPrices();toast('Draft saved. It is not public until a monitor publishes it.');}else{data.alert_pct=Number(data.alert_pct);await api('/commodities/'+form.dataset.catalog,data,'PUT');catalog=await api('/catalog');showCatalog();toast('Configured reference updated.');}}catch(error){if($('#form-error')&&form.id==='price-form'){$('#form-error').className='error';$('#form-error').textContent=error.message;}else toast(error.message);}finally{button.disabled=false;}});
if($('#price-rows')||$('#pipeline-rows'))api('/session').then(async data=>{csrf=data.csrf;user=data.user;if($('#price-rows')){catalog=await api('/catalog');showCatalog();const initial=new URLSearchParams(location.search);for(const [key,id]of priceFilters){const value=initial.get(key);if(value){if(key==='week')$(id).add(new Option(value,value));$(id).value=value;}}if(importRun&&!initial.has('status'))$('#filter-status').value='draft';await loadPrices();}await loadRuns();}).catch(error=>toast(error.message));



// Short polling avoids holding Waitress worker threads open for idle SSE clients.
// Only data regions are replaced: filters, file selections and editors stay intact.
if(location.pathname==='/'||$('#price-rows')||$('#pipeline-rows')){
 let liveVersion=null,liveUser,liveBusy=false,liveTimer;
 async function checkLive(){
  if(liveBusy||document.hidden)return;
  liveBusy=true;
  try{
   const snapshot=await api('/live-version'+(location.pathname==='/'?'?scope=public':''));
   if(liveVersion===null){liveVersion=snapshot.version;liveUser=snapshot.user_id;return;}
   if(liveUser!==snapshot.user_id){location.reload();return;}
   if(snapshot.version===liveVersion)return;
   // Retry later while someone is typing or editing; never discard their work.
   const focused=document.activeElement;
   if($('#editor')?.open||focused?.matches('input,select,textarea')||document.querySelector('[data-catalog]:focus-within'))return;
   if(location.pathname==='/'){
    const response=await fetch(location.href,{cache:'no-store'});
    if(!response.ok)throw Error('Live board unavailable');
    const fresh=new DOMParser().parseFromString(await response.text(),'text/html');
    const regions=[...document.querySelectorAll('[data-live-board]')];
    const replacements=[...fresh.querySelectorAll('[data-live-board]')];
    if(regions.length!==replacements.length)throw Error('Live board changed');
    regions.forEach((region,index)=>region.replaceWith(replacements[index]));
   }else{
    if($('#price-rows')){
     if(!user)return;
     await loadPrices();
     catalog=await api('/catalog');if(!document.querySelector('[data-catalog][data-unsaved]'))showCatalog();
    }
    await loadRuns();
   }
   liveVersion=snapshot.version;
  }catch(error){/* Keep the current view and retry after transient outages. */}
  finally{liveBusy=false;}
 }
 function scheduleLive(){clearTimeout(liveTimer);liveTimer=setTimeout(async()=>{await checkLive();scheduleLive();},3000);}
 checkLive();scheduleLive();
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkLive();});
 window.addEventListener('online',checkLive);
}
