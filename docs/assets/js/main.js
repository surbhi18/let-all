// The same navigation works on mobile and desktop.
const menu = document.querySelector('#menu');
const nav = document.querySelector('#navigation');
const groups = nav.querySelectorAll('details');

function closeNavigation() {
  for (const group of groups) group.open = false;
  menu.setAttribute('aria-expanded', 'false');
}

menu.addEventListener('click', () => {
  if (menu.getAttribute('aria-expanded') === 'true') closeNavigation();
  else menu.setAttribute('aria-expanded', 'true');
});
for (const group of groups) {
  group.addEventListener('toggle', () => {
    if (group.open) for (const other of groups) if (group !== other) other.open = false;
  });
}
document.addEventListener('click', event => {
  if (!event.target.closest('#header')) closeNavigation();
});
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  const open = nav.querySelector('details[open]');
  if (open) {
    open.open = false;
    open.querySelector('summary').focus();
  } else if (menu.getAttribute('aria-expanded') === 'true') {
    closeNavigation();
    menu.focus();
  }
});

document.getElementById('header').classList.add('menu-ready');

// Preserve deep links to workshop sessions and code-of-conduct sections.
for (const list of document.querySelectorAll('[role="tablist"]')) {
  const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
  const panel = tab => document.getElementById(tab.getAttribute('aria-controls'));
  function select(tab) {
    for (const item of tabs) {
      const active = item === tab;
      item.setAttribute('aria-selected', String(active));
      item.tabIndex = active ? 0 : -1;
      item.classList.toggle('active', active);
      panel(item).classList.toggle('active', active);
    }
  }
  function selectFromURL() {
    const target = document.getElementById(location.hash.slice(1));
    select(tabs.find(item => target && panel(item).contains(target)) || tabs[0]);
    if (target && tabs.some(tab => panel(tab).contains(target))) target.scrollIntoView();
  }
  for (const [index, tab] of tabs.entries()) {
    panel(tab).tabIndex = 0;
    tab.addEventListener('click', event => {
      event.preventDefault();
      select(tab);
      history.replaceState(null, '', tab.hash);
    });
    tab.addEventListener('keydown', event => {
      const next = {ArrowLeft:index-1, ArrowUp:index-1, ArrowRight:index+1,
                    ArrowDown:index+1, Home:0, End:tabs.length-1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      const target = tabs[(next + tabs.length) % tabs.length];
      target.focus();
      target.click();
    });
  }
  panel(tabs[0]).parentElement.classList.add('tabs-ready');
  selectFromURL();
  window.addEventListener('hashchange', selectFromURL);
}

const topLink = document.querySelector('.back-to-top');
function showTopLink() { topLink.hidden = window.scrollY < 250; }
window.addEventListener('scroll', showTopLink, {passive:true});
showTopLink();
