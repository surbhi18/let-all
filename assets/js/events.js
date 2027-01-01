// Every event is in the HTML. Reveal the controls only when filtering is available.
(() => {
  const form = document.querySelector('.event-filters');
  const output = form.querySelector('output');
  const groups = document.querySelectorAll('.event-list section');
  const fields = Array.from(form.querySelectorAll('[name]'));
  const params = new URLSearchParams(location.search);
  for (const field of fields) field.value = params.get(field.name) || '';

  function filter() {
    const query = new URLSearchParams(new FormData(form));
    const terms = (query.get('q') || '').trim().toLowerCase().split(/\s+/);
    const year = query.get('year');
    const type = query.get('type');
    let count = 0;
    for (const group of groups) {
      const y = group.dataset.year;
      const before = count;
      for (const row of group.querySelectorAll('article')) {
        const text = [y, row.dataset.type, row.dataset.people, row.textContent].join(' ').toLowerCase();
        row.hidden = Boolean((year && year !== y) || (type && type !== row.dataset.type) ||
                             !terms.every(term => text.includes(term)));
        if (!row.hidden) count++;
      }
      group.hidden = count === before;
    }
    output.textContent = count === 0 ? 'No matching events' : count + (count === 1 ? ' event' : ' events');
    for (const field of fields) if (!field.value) query.delete(field.name);
    if (location.protocol === 'https:' || location.protocol === 'http:') {
      const url = new URL(location.href);
      url.search = query.toString();
      history.replaceState(null, '', url);
    }
  }

  form.addEventListener('input', filter);
  form.addEventListener('submit', event => event.preventDefault());
  form.addEventListener('reset', () => setTimeout(filter, 0));
  filter();
  form.hidden = false;
})();
