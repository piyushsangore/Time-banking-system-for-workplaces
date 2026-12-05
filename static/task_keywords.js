for (const picker of document.querySelectorAll('[data-keyword-picker]')) {
  const search = picker.querySelector('[data-search]');
  const optionsBox = picker.querySelector('[data-options]');
  const selectedBox = picker.querySelector('[data-selected]');
  const message = picker.querySelector('[data-keyword-message]');
  const count = picker.querySelector('[data-count]');
  const more = picker.querySelector('[data-more]');
  const other = picker.querySelector('[data-other]');
  const custom = picker.querySelector('[data-custom-input]');
  const add = picker.querySelector('[data-add]');
  const overlay = picker.querySelector('[data-bs-toggle="dropdown"]');
  const liveOnly = picker.dataset.live === 'true';
  const limit = Number(picker.dataset.max);
  const selected = new Map([...selectedBox.querySelectorAll('input')]
    .map(input => [input.value, input.dataset.label]));
  let options = [];
  let nextOffset = null;
  let optionsRequest;
  let timer;

  function atLimit() {
    return limit > 0 && selected.size >= limit;
  }

  function button(label, style, action) {
    const element = document.createElement('button');
    element.type = 'button';
    element.className = 'btn btn-sm ' + style;
    element.textContent = label;
    element.addEventListener('click', action);
    return element;
  }

  function select(option, moveFocus = false) {
    if (atLimit() || selected.has(option._id)) return;
    selected.set(option._id, option.display_name);
    render();
    if (moveFocus) selectedBox.lastElementChild.focus();
  }

  function render() {
    count.textContent = limit
      ? `${limit - selected.size} of ${limit} slots left`
      : selected.size ? `${selected.size} selected` : '';
    selectedBox.replaceChildren();
    for (const [key, label] of selected) {
      const input = document.createElement('input');
      input.type = 'hidden';
      input.name = 'keywords';
      input.value = limit ? label : key;
      const chip = button(label + ' ×', 'btn-outline-secondary keyword-chip', () => {
        selected.delete(key);
        render();
        const focusTarget = search.getClientRects().length ? search : picker.querySelector('summary');
        focusTarget.focus();
      });
      chip.setAttribute('aria-label', 'Remove ' + label);
      selectedBox.append(input, chip);
    }
    optionsBox.replaceChildren();
    for (const option of options) {
      const label = liveOnly ? option.display_name + ' (' + option.live_task_count + ')' : option.display_name;
      const choice = button(label, 'btn-outline-secondary', () => select(option, true));
      choice.disabled = atLimit() || selected.has(option._id);
      optionsBox.append(choice);
    }
    if (other) {
      other.disabled = atLimit();
      add.disabled = atLimit();
    }
  }

  async function requestOptions(params, signal) {
    const url = new URL(picker.dataset.optionsUrl, window.location.href);
    url.search = new URLSearchParams(liveOnly ? {...params, live: '1'} : params);
    const response = await fetch(url, {headers: {Accept: 'application/json'}, signal});
    if (!(response.headers.get('Content-Type') || '').includes('application/json')) {
      throw new Error('Keywords are unavailable. Reload the page and try again.');
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    return data;
  }

  async function loadOptions(offset = 0) {
    optionsRequest?.abort();
    const controller = new AbortController();
    optionsRequest = controller;
    more.hidden = true;
    message.textContent = 'Loading keywords…';
    try {
      const result = await requestOptions({q: search.value, offset}, controller.signal);
      if (controller.signal.aborted) return;
      options = offset ? [...options, ...result.options] : result.options;
      nextOffset = result.next_offset;
      more.hidden = nextOffset === null;
      render();
      message.textContent = options.length ? '' : 'No keywords found.';
    } catch (error) {
      if (!controller.signal.aborted) message.textContent = error.message;
    }
  }

  function preventEnter(input) {
    input.addEventListener('keydown', event => {
      if (event.key === 'Enter') event.preventDefault();
    });
  }

  if (overlay) {
    overlay.addEventListener('shown.bs.dropdown', () => {
      loadOptions();
      search.focus();
    });
    overlay.addEventListener('hidden.bs.dropdown', () => {
      clearTimeout(timer);
      optionsRequest?.abort();
    });
  } else {
    picker.querySelector('details').addEventListener('toggle', event => {
      if (event.currentTarget.open) loadOptions();
    });
  }
  search.addEventListener('input', () => {
    optionsRequest?.abort();
    clearTimeout(timer);
    options = [];
    more.hidden = true;
    render();
    timer = setTimeout(() => loadOptions(), 150);
  });
  preventEnter(search);
  more.addEventListener('click', () => loadOptions(nextOffset));
  if (other) {
    other.addEventListener('click', () => {
      picker.querySelector('[data-custom]').hidden = false;
      custom.focus();
    });
    preventEnter(custom);
    add.addEventListener('click', async () => {
      try {
        const option = await requestOptions({exact: custom.value});
        select(option);
        custom.value = '';
        message.textContent = '';
      } catch (error) {
        message.textContent = error.message;
      }
    });
  }
  render();
}
