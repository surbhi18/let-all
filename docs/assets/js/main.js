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
    const tab = tabs.find(item => target && panel(item).contains(target));
    if (tab) {
      select(tab);
      // A student speaker link can point into a collapsed talk in either session.
      if (target.matches('details.abstract')) {
        target.closest('.talks').open = true;
        target.open = true;
        target.closest('li').scrollIntoView();
        return;
      }
      // Keep the tab controls in view for links to a whole panel.
      (target === panel(tab) ? list : target).scrollIntoView();
    } else {
      select(tabs.find(item => item.classList.contains('active')) || tabs[0]);
    }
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
