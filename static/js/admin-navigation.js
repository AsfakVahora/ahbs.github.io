/* Native dialog keeps focus, Escape and background interaction accessible. */
(() => {
  const dialog = document.getElementById('admin-menu');
  const triggers = [...document.querySelectorAll('[data-menu-open]')];
  let opener;
  const sync = () => {
    const open = !!dialog?.open;
    document.body.classList.toggle('hb-menu-open', open);
    triggers.forEach(el => el.setAttribute('aria-expanded', String(open)));
  };
  triggers.forEach(button => {
    button.setAttribute('aria-expanded', 'false');
    button.addEventListener('click', () => {
      if (!dialog || dialog.open) return;
      opener = button;
      dialog.showModal();
      sync();
    });
  });
  if (dialog) {
    dialog.querySelector('[data-menu-close]').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const box = dialog.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) dialog.close();
    });
    dialog.addEventListener('close', () => { sync(); opener?.focus(); });
    matchMedia('(min-width:901px)').addEventListener('change', event => {
      if (event.matches && dialog.open) dialog.close();
    });
  }
  // Use the server-generated URLs, including any language or mount prefix.
  const links = [...document.querySelectorAll('[data-nav-section]')];
  const path = location.pathname.replace(/\/$/, '') || '/ahbs.github.io/';
  const paths = [...new Set(links.map(a => new URL(a.href).pathname.replace(/\/$/, '') || '/ahbs.github.io/'))];
  const selected = paths.filter(p => p === path || (p !== '/ahbs.github.io/' && path.startsWith(p + '/ahbs.github.io/'))).sort((a,b) => b.length-a.length)[0];
  links.forEach(a => {
    const target = new URL(a.href).pathname.replace(/\/$/, '') || '/ahbs.github.io/';
    if (target === selected) a.setAttribute('aria-current', 'page');
  });
  if (selected && !document.querySelector('.hb-bottom-nav a[aria-current="page"]')) {
    document.querySelector('.hb-bottom-nav [data-menu-open]')?.setAttribute('aria-current', 'page');
  }
  document.querySelectorAll('main table').forEach(table => {
    if (table.parentElement.classList.contains('overflow-x-auto')) return;
    const wrap = document.createElement('div');
    wrap.className = 'hb-table-scroll';
    wrap.tabIndex = 0;
    table.before(wrap);
    wrap.append(table);
  });
})();
