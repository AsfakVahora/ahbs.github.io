(() => {
 const nativeFetch=window.fetch.bind(window);
 window.fetch=(input,options)=>{
  const url=new URL(typeof input==='string'?input:input.url||String(input),location.origin);
  if(url.pathname==='/ahbs.github.io/docs/workspace/metrics/')return nativeFetch('/ahbs.github.io/docs/preview-data/metrics-'+(url.searchParams.get('months')||'6')+'-'+(url.searchParams.get('hall')||'all')+'.json',options);
  if(url.pathname==='/ahbs.github.io/docs/api/v1/calendar/')return nativeFetch('/ahbs.github.io/docs/preview-data/calendar-'+url.searchParams.get('month')+'.json',options).then(r=>r.ok?r:new Response(JSON.stringify({halls:[],bookings:[]}),{status:200,headers:{'Content-Type':'application/json'}}));
  return nativeFetch(input,options);
 };
})();