(() => {
 const nativeFetch=window.fetch.bind(window);
 window.fetch=(input,options)=>{
  const url=new URL(typeof input==='string'?input:input.url||String(input),location.origin);
  if(url.pathname==='/ahbs.github.io/docs/workspace/metrics/')return nativeFetch('/ahbs.github.io/docs/preview-data/metrics-'+(url.searchParams.get('months')||'6')+'-'+(url.searchParams.get('hall')||'all')+'.json',options);
  if(url.pathname==='/ahbs.github.io/docs/api/v1/calendar/')return nativeFetch('/ahbs.github.io/docs/preview-data/calendar-'+url.searchParams.get('month')+'.json',options).then(r=>r.ok?r:new Response(JSON.stringify({halls:[],bookings:[]}),{status:200,headers:{'Content-Type':'application/json'}}));
  return nativeFetch(input,options);
 };
 if(location.pathname==='/ahbs.github.io/docs/social/connections/'&&location.search){
  const p=new URLSearchParams(location.search).get('platform');
  if(['instagram','facebook','youtube','whatsapp'].includes(p))nativeFetch('/ahbs.github.io/docs/preview-data/connection-'+p+'.html').then(r=>r.text()).then(html=>{const doc=new DOMParser().parseFromString(html,'text/html');document.querySelector('main').replaceChildren(...doc.querySelector('main').childNodes);document.querySelectorAll('main form').forEach(f=>f.addEventListener('submit',e=>{e.preventDefault();note()}));});
 }

 const note=()=>{document.querySelector('.preview-toast')?.remove();const el=document.createElement('div');el.className='preview-toast';el.role='status';el.textContent='Design preview only. This action works in the full Django project.';document.body.append(el);setTimeout(()=>el.remove(),4000)};
 document.addEventListener('submit',e=>{
 e.preventDefault();
 if(e.target.querySelector('#social-search')){
  const q=document.querySelector('#social-search').value.toLowerCase(),status=document.querySelector('#social-status').value;
  document.querySelectorAll('.social-post').forEach(el=>el.hidden=!!((q&&!el.querySelector('h3').textContent.toLowerCase().includes(q))||(status&&el.dataset.postStatus!==status)));
  return;
 }
 note();
 },true);
 document.querySelectorAll('select[onchange]').forEach(el=>{el.removeAttribute('onchange');el.addEventListener('change',note)});
 document.querySelectorAll('a').forEach(a=>{if(/\/backup\/download|\.pdf|\/export|\/receipt|wa\.me|\/lock\//.test(a.href))a.addEventListener('click',e=>{e.preventDefault();note()})});
 document.querySelector('#preview-phone')?.addEventListener('click',()=>location.href='/ahbs.github.io/docs/mobile.html');
})();
