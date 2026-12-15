(() => {
  const body=document.body;
  try {body.classList.toggle('studio-dark',localStorage.getItem('ahbs-appearance')==='dark')}catch{}
  document.querySelector('[data-theme-toggle]')?.addEventListener('click',()=>{
    const dark=body.classList.toggle('studio-dark');
    try{localStorage.setItem('ahbs-appearance',dark?'dark':'light')}catch{}
    document.dispatchEvent(new Event('studio-theme'));
  });
  document.querySelectorAll('form[data-confirm]').forEach(f=>f.addEventListener('submit',e=>{if(!confirm(f.dataset.confirm))e.preventDefault()}));
  const title=document.querySelector('#id_title'),caption=document.querySelector('#id_caption'),asset=document.querySelector('#id_asset');
  title?.addEventListener('input',()=>{const el=document.querySelector('[data-title-preview]');if(el)el.textContent=title.value||'An occasion to remember.'});
  caption?.addEventListener('input',()=>{const el=document.querySelector('[data-caption-preview]');if(el)el.textContent=caption.value||'Your caption will appear here…'});
  let objectURL;
  asset?.addEventListener('change',()=>{
    const file=asset.files[0],frame=document.querySelector('[data-composer-media]');if(!file||!frame)return;
    if(objectURL)URL.revokeObjectURL(objectURL);
    if(!file.type.startsWith('image/')&&!file.type.startsWith('video/'))return;
    objectURL=URL.createObjectURL(file);const media=document.createElement(file.type.startsWith('video/')?'video':'img');
    media.src=objectURL;media.alt='Selected post media';if(media.tagName==='VIDEO')media.controls=true;
    frame.replaceChildren(media);
  });
  const root=document.querySelector('[data-analytics]');if(!root)return;
  let latest,charts=[],controller;
  const colors=['#52633c','#c4cf91','#b6923c','#88a697','#b67b72','#9e9a80'];
  const inr=n=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0}).format(n);
  const text=(tag,value)=>{const e=document.createElement(tag);e.textContent=value;return e};
  const table=(key,headers,rows)=>{
    const holder=root.querySelector('[data-table="'+key+'"]');if(!holder)return;
    const t=document.createElement('table'),head=document.createElement('thead'),hr=document.createElement('tr'),body=document.createElement('tbody');
    headers.forEach(v=>hr.append(text('th',v)));head.append(hr);
    rows.forEach(row=>{const tr=document.createElement('tr');row.forEach(v=>tr.append(text('td',v)));body.append(tr)});
    if(!rows.length){const row=document.createElement('tr'),cell=text('td','No records in this period.');cell.colSpan=headers.length;row.append(cell);body.append(row)}
    t.append(head,body);holder.replaceChildren(t);
  };
  function render(d){
    charts.forEach(c=>c.destroy());charts=[];
    root.querySelectorAll('[data-finance]').forEach(el=>el.hidden=!d.show_finance);
    root.querySelector('[data-period]').textContent=d.period;
    root.querySelectorAll('[data-stat]').forEach(el=>{const k=el.dataset.stat;el.textContent=d[k]==null?'—':k==='pending'?inr(d[k]):['occupancy','cancellation_rate'].includes(k)?d[k]+'%':d[k]});
    const ink=getComputedStyle(body).getPropertyValue('--hb-muted').trim(),line=getComputedStyle(body).getPropertyValue('--hb-line').trim();
    const hallFiltered=!!root.querySelector('[data-hall]')?.value;
    const labels=d.months.map(m=>new Intl.DateTimeFormat('en-IN',{month:'short',year:'2-digit'}).format(new Date(m+'-01T12:00:00')));
    const make=(key,type,data,extra={})=>{const canvas=root.querySelector('[data-chart="'+key+'"]');if(!canvas||!window.Chart)return;
      charts.push(new Chart(canvas,{type,data,options:{responsive:true,maintainAspectRatio:false,animation:matchMedia('(prefers-reduced-motion: reduce)').matches?false:{duration:400},plugins:{legend:{position:'bottom',labels:{color:ink,boxWidth:9,boxHeight:9,font:{size:10},padding:18}}},...(type==='doughnut'?{cutout:'72%'}:{scales:{x:{grid:{display:false},ticks:{color:ink,font:{size:10}}},y:{beginAtZero:true,grid:{color:line},ticks:{color:ink,font:{size:10},precision:0}}}}),...extra}}));
    };
    make('bookings','line',{labels,datasets:[{label:'Bookings',data:d.bookings,borderColor:'#52633c',backgroundColor:'#52633c18',fill:true,tension:.35,pointRadius:3}]});
    table('bookings',['Month','Bookings'],d.months.map((m,i)=>[m,d.bookings[i]]));
    for(const key of ['statuses','events']){
      const entries=Object.entries(d[key]);make(key,'doughnut',{labels:entries.map(([k])=>k[0].toUpperCase()+k.slice(1)),datasets:[{data:entries.map(([,v])=>v),backgroundColor:colors,borderWidth:0}]});
      table(key,[key==='statuses'?'Status':'Event','Bookings'],entries);
    }
    make('occupancy','bar',{labels:d.hall_occupancy.map(h=>h.name),datasets:[{label:'Occupancy %',data:d.hall_occupancy.map(h=>h.value),backgroundColor:colors,borderRadius:8}]},{indexAxis:'y',scales:{x:{min:0,max:100,grid:{color:line},ticks:{color:ink,callback:v=>v+'%'}},y:{grid:{display:false},ticks:{color:ink}}}});
    table('occupancy',['Hall','Occupancy (next 30 days)'],d.hall_occupancy.map(h=>[h.name,h.value+'%']));
    if(d.show_finance){
      const ds=[{label:'Income',data:d.income,backgroundColor:'#52633c',borderRadius:6}];
      if(!hallFiltered)ds.push({label:'Expenses',data:d.expenses,backgroundColor:'#b6923c',borderRadius:6},{type:'line',label:'Profit',data:d.income.map((v,i)=>v-d.expenses[i]),borderColor:'#88a697',backgroundColor:'#88a697',tension:.35,pointRadius:3});
      make('money','bar',{labels,datasets:ds});
      table('money',hallFiltered?['Month','Hall income']:['Month','Income','Expenses','Profit'],d.months.map((m,i)=>hallFiltered?[m,inr(d.income[i])]:[m,inr(d.income[i]),inr(d.expenses[i]),inr(d.income[i]-d.expenses[i])]));
      root.querySelector('[data-profit-note]').textContent=hallFiltered?'Hall income shown. Expenses are business-wide and cannot be attributed to one hall.':'Cash basis · income minus recorded expenses. This is not a revenue forecast.';
      make('expenses','doughnut',{labels:d.expense_categories.map(v=>v.name),datasets:[{data:d.expense_categories.map(v=>v.value),backgroundColor:colors,borderWidth:0}]});
      table('expenses',['Category','Business-wide expense'],d.expense_categories.map(v=>[v.name,inr(v.value)]));
      const queue=root.querySelector('[data-collection]');queue.replaceChildren();
      d.collection_queue.forEach(row=>{const a=document.createElement('a');a.href='/ahbs.github.io/bookings/'+row.id+'/ahbs.github.io/';a.className='collection-row';const left=document.createElement('div');left.append(text('b',row.name),text('small',row.hall+' · '+row.date+(row.overdue?' · Overdue':'')));a.append(left,text('strong',inr(row.balance)));queue.append(a)});
      if(!d.collection_queue.length)queue.append(text('p','No outstanding balances.'));
    }
    root.querySelector('[data-updated]').textContent='Updated '+new Date().toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'})+' · refreshes every 60 seconds';
  }
  async function load(){
    controller?.abort();controller=new AbortController();
    const url=new URL(root.dataset.metricsUrl,location.origin);url.searchParams.set('months',root.querySelector('[data-months]').value);url.searchParams.set('hall',root.querySelector('[data-hall]')?.value||'');
    const error=root.querySelector('[data-metrics-error]');error.hidden=true;
    try{const r=await fetch(url,{signal:controller.signal,headers:{'Accept':'application/json'}});if(!r.ok)throw Error('Metrics could not be loaded. Use Refresh to try again.');latest=await r.json();render(latest)}catch(e){if(e.name==='AbortError')return;error.textContent=e.message;error.hidden=false;}
  }
  root.querySelectorAll('[data-months],[data-hall]').forEach(el=>el.addEventListener('change',load));
  root.querySelector('[data-refresh]').addEventListener('click',load);
  document.addEventListener('studio-theme',()=>{if(latest)render(latest)});
  root.querySelector('[data-export]').addEventListener('click',()=>{
    if(!latest)return;
    const rows=[['Month','Bookings',...(latest.show_finance?['Income','Business-wide expenses']:[])],...latest.months.map((m,i)=>[m,latest.bookings[i],...(latest.show_finance?[latest.income[i],latest.expenses[i]]:[])])];
    const csv=rows.map(row=>row.map(v=>'"'+String(v).replace(/"/ahbs.github.io/g,'""')+'"').join(',')).join('\n');
    const url=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='anand-hall-analytics.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  load();setInterval(()=>{if(!document.hidden)load()},60000);
})();
