/* Public sample-data demonstration only. This is not server authentication. */
(() => {
 const base='/ahbs.github.io/';
 const login=base+'login.html';
 const current=location.pathname;
 const isLogin=current===login;
 let authenticated=false;
 try{authenticated=sessionStorage.getItem('ahbs-demo-auth')==='yes'}catch{}
 const returnPath=()=>{
  const raw=new URLSearchParams(location.search).get('next')||base;
  try{const u=new URL(raw,location.origin);return u.origin===location.origin&&u.pathname.startsWith(base)&&u.pathname!==login?u.pathname+u.search+u.hash:base}catch{return base}
 };
 if(!isLogin&&!authenticated){location.replace(login+'?next='+encodeURIComponent(current+location.search));return}
 document.addEventListener('DOMContentLoaded',()=>{
  const form=document.querySelector('#demo-login-form');
  if(form)form.addEventListener('submit',e=>{
   e.preventDefault();e.stopImmediatePropagation();
   const error=document.querySelector('#demo-login-error');
   const username=form.elements.username.value.trim();
   const password=form.elements.password.value;
   if(username!=='admin'||password!=='Demo@123'){error.textContent='Use the demo ID admin and password Demo@123.';error.hidden=false;return}
   try{sessionStorage.setItem('ahbs-demo-auth','yes')}catch{error.textContent='Allow session storage in this browser to open the demo.';error.hidden=false;return}
   location.replace(returnPath());
  },true);
  document.querySelector('#show-password')?.addEventListener('click',function(){const input=document.querySelector('#demo-password');const showing=input.type==='password';input.type=showing?'text':'password';this.textContent=showing?'Hide':'Show';this.setAttribute('aria-pressed',String(showing))});
  const logout=()=>{try{sessionStorage.removeItem('ahbs-demo-auth')}catch{}location.replace(login)};
  document.querySelectorAll('form').forEach(f=>{
   if(f.action.includes('/accounts/logout/'))f.addEventListener('submit',e=>{e.preventDefault();e.stopImmediatePropagation();logout()},true);
  });
 });
})();
