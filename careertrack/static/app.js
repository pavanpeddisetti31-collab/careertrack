'use strict';

(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const statuses = ['Saved', 'Applied', 'Shortlisted', 'Assessment', 'Interview', 'Offer Received', 'Rejected', 'Withdrawn'];
  const colors = ['#c8b9ea', '#8b6dcf', '#a998ed', '#dfb865', '#6e9bd2', '#75bda1', '#dc999c', '#bbbcc7'];
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
  const badge = status => `<span class="status-badge status-${status.toLowerCase().replaceAll(' ', '-')}"><span></span>${esc(status)}</span>`;
  const date = value => value ? new Date(value.length === 10 ? value + 'T12:00:00' : value).toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'}) : '—';
  const datetime = value => new Date(value).toLocaleString(undefined, {day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit'});
  const dateKey = value => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
  const empty = (title, text) => `<div class="empty-state"><div class="empty-icon">↗</div><h3>${esc(title)}</h3><p>${esc(text)}</p></div>`;
  const loading = text => `<div class="loading-state"><span class="spinner-border spinner-border-sm" aria-hidden="true"></span>${esc(text)}</div>`;

  async function api(url, options = {}) {
    const headers = {'X-CSRFToken': $('meta[name="csrf-token"]').content, ...options.headers};
    if (options.body && !(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(options.body);
    }
    let response;
    try { response = await fetch(url, {...options, headers, credentials: 'same-origin'}); }
    catch (_) { throw new Error('Unable to connect. Check your connection and try again.'); }
    if (response.status === 401) {
      location.assign('/login');
      throw new Error('Your session expired. Please sign in again.');
    }
    if (response.status === 204) return null;
    let data;
    try { data = await response.json(); }
    catch (_) { throw new Error('The server returned an unexpected response. Please try again.'); }
    if (!response.ok) throw new Error(data.error || 'Unable to complete the request.');
    return data;
  }

  function toast(message, error = false) {
    const element = document.createElement('div');
    element.className = `toast${error ? ' error-toast' : ''}`;
    element.setAttribute('role', 'status');
    element.innerHTML = '<div class="toast-body d-flex justify-content-between align-items-center gap-3"><span></span><button class="btn-close" data-bs-dismiss="toast" aria-label="Dismiss notification"></button></div>';
    $('span', element).textContent = message;
    $('#toasts').append(element);
    const instance = bootstrap.Toast.getOrCreateInstance(element, {delay: error ? 10000 : 4500});
    element.addEventListener('hidden.bs.toast', () => element.remove());
    instance.show();
  }

  function busy(button, state) {
    if (state) {
      button.dataset.previous = button.innerHTML;
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
      button.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Saving…';
    } else {
      button.disabled = false;
      button.removeAttribute('aria-busy');
      if (button.dataset.previous) button.innerHTML = button.dataset.previous;
    }
  }

  function showError(target, error, retry) {
    target.innerHTML = `<div class="error-state"><p>${esc(error.message)}</p><button class="btn btn-outline-secondary" type="button">Try again</button></div>`;
    $('button', target).addEventListener('click', retry, {once: true});
    target.setAttribute('aria-busy', 'false');
  }

  function confirmDelete(message) {
    return new Promise(resolve => {
      const dialog = $('#confirm-dialog');
      $('#confirm-message').textContent = message;
      const controller = new AbortController();
      const signal = controller.signal;
      const done = result => { controller.abort(); dialog.close(); resolve(result); };
      $('#confirm-cancel').addEventListener('click', () => done(false), {signal});
      $('#confirm-accept').addEventListener('click', () => done(true), {signal});
      dialog.addEventListener('cancel', event => { event.preventDefault(); done(false); }, {signal});
      dialog.showModal();
      $('#confirm-cancel').focus();
    });
  }

  $('#theme-toggle')?.addEventListener('click', () => {
    const theme = document.documentElement.dataset.bsTheme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.bsTheme = theme;
    try { localStorage.setItem('careertrack-theme', theme); } catch (_) { /* Theme still works without storage. */ }
    window.dispatchEvent(new Event('themechange'));
  });

  function closeMenu() {
    $('#sidebar')?.classList.remove('open');
    if ($('#sidebar-backdrop')) $('#sidebar-backdrop').hidden = true;
    $('#menu-toggle')?.setAttribute('aria-expanded', 'false');
  }
  $('#menu-toggle')?.addEventListener('click', () => {
    const open = $('#sidebar').classList.toggle('open');
    $('#sidebar-backdrop').hidden = !open;
    $('#menu-toggle').setAttribute('aria-expanded', String(open));
  });
  $('#sidebar-backdrop')?.addEventListener('click', closeMenu);
  document.addEventListener('keydown', event => { if (event.key === 'Escape') closeMenu(); });
  $$('[data-datetime]').forEach(element => { element.textContent = datetime(element.dataset.datetime); });
  $$('.flash-toast').forEach(element => bootstrap.Toast.getOrCreateInstance(element, {delay: 6500}).show());
  $$('.needs-loading').forEach(form => form.addEventListener('submit', () => busy($('[type="submit"]', form), true)));

  async function initDashboard() {
    if (!$('#trend-chart')) return;
    let data;
    try { data = await api('/api/analytics'); }
    catch (error) { $('#trend-summary').textContent = error.message; return; }
    if (typeof Chart === 'undefined') { $('#trend-summary').textContent = 'Chart assets could not load. Statistics above are still available.'; return; }
    const textColor = () => getComputedStyle(document.documentElement).getPropertyValue('--ct-muted').trim();
    const lineColor = () => getComputedStyle(document.documentElement).getPropertyValue('--ct-line').trim();
    let interval = 'weekly';
    const ctx = $('#trend-chart').getContext('2d');
    const gradient = ctx.createLinearGradient(0, 0, 0, 250);
    gradient.addColorStop(0, '#a88bdf28'); gradient.addColorStop(1, '#a88bdf00');
    const trend = new Chart(ctx, {
      type: 'line',
      data: {labels: data.weekly.map(row => row.label), datasets: [{label: 'Submitted applications', data: data.weekly.map(row => row.count), borderColor: '#a38ad6', backgroundColor: gradient, fill: true, borderWidth: 2, tension: .35, pointRadius: 3, pointHoverRadius: 5, pointBackgroundColor: '#fff', pointBorderWidth: 2}]},
      options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {display: false}}, interaction: {intersect: false, mode: 'index'}, scales: {y: {beginAtZero: true, ticks: {precision: 0, color: textColor(), font: {size: 9}, padding: 10}, grid: {color: lineColor()}, border: {display: false}}, x: {grid: {display: false}, ticks: {color: textColor(), font: {size: 9}, maxRotation: 0}, border: {display: false}}}}
    });
    const total = Object.values(data.status_distribution).reduce((sum, count) => sum + count, 0);
    const distribution = new Chart($('#status-chart'), {
      type: 'doughnut', data: {labels: total ? statuses : ['No applications'], datasets: [{data: total ? statuses.map(status => data.status_distribution[status]) : [1], backgroundColor: total ? colors : [lineColor()], borderWidth: 0, spacing: total ? 3 : 0, borderRadius: 3, hoverOffset: 3}]},
      options: {responsive: true, maintainAspectRatio: false, cutout: '78%', plugins: {legend: {display: false}, tooltip: {enabled: Boolean(total)}}}
    });
    function summary() {
      $('#trend-summary').textContent = `${interval === 'weekly' ? 'Last 8 weeks' : 'Last 6 months'} · ` + data[interval].map(row => `${row.label}: ${row.count}`).join(' · ');
    }
    summary();
    $$('[data-trend]').forEach(button => button.addEventListener('click', () => {
      interval = button.dataset.trend;
      $$('[data-trend]').forEach(other => { other.classList.toggle('active', other === button); other.setAttribute('aria-pressed', String(other === button)); });
      trend.data.labels = data[interval].map(row => row.label);
      trend.data.datasets[0].data = data[interval].map(row => row.count);
      trend.update(); summary();
    }));
    window.addEventListener('themechange', () => {
      for (const axis of ['x', 'y']) trend.options.scales[axis].ticks.color = textColor();
      trend.options.scales.y.grid.color = lineColor();
      if (!total) distribution.data.datasets[0].backgroundColor = [lineColor()];
      trend.update(); distribution.update();
    });
  }

  async function initApplications() {
    const form = $('#application-filters');
    if (!form) return;
    const target = $('#applications-results');
    let page = 1;
    let sequence = 0;
    const initial = new URLSearchParams(location.search);
    for (const element of form.elements) if (element.name && initial.has(element.name)) element.value = initial.get(element.name);
    const params = () => new URLSearchParams([...new FormData(form)].filter(([, value]) => value));
    async function load() {
      const id = ++sequence;
      target.setAttribute('aria-busy', 'true');
      target.innerHTML = loading('Finding your opportunities…');
      const query = params(); query.set('page', page);
      history.replaceState(null, '', '/applications?' + query);
      $('#export-filtered').href = '/reports/export.csv?' + query;
      try {
        const data = await api('/api/applications?' + query);
        if (id !== sequence) return;
        if (!data.items.length) {
          target.innerHTML = empty('No opportunities in this view', 'Try adjusting your filters, or add an application to start your next chapter.');
        } else {
          target.innerHTML = `<div class="table-responsive"><table class="table application-table"><thead><tr><th>Opportunity</th><th>Location / work mode</th><th>Status</th><th>Applied</th><th>Next step</th></tr></thead><tbody>${data.items.map((item, index) => `<tr><td><a class="opportunity" href="/applications/${item.id}"><span class="company-avatar avatar-tone-${index % 4}">${esc(item.company[0].toUpperCase())}</span><span><strong>${esc(item.job_title)}</strong><small>${esc(item.company)}</small></span></a></td><td><span>${esc(item.location || 'Not specified')}</span><small class="d-block text-muted">${esc(item.work_mode)}</small></td><td>${badge(item.status)}</td><td class="date-cell">${date(item.application_date)}</td><td><a class="text-link" href="/applications/${item.id}">View details →</a></td></tr>`).join('')}</tbody></table></div>`;
        }
        target.insertAdjacentHTML('beforeend', `<div class="table-footer"><span>${data.total} ${data.total === 1 ? 'opportunity' : 'opportunities'} found</span><div class="pagination-controls"><button class="btn btn-light" data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>← Previous</button><span>${data.pages ? page : 0} / ${data.pages}</span><button class="btn btn-light" data-page="${page + 1}" ${page >= data.pages ? 'disabled' : ''}>Next →</button></div></div>`);
        $$('[data-page]', target).forEach(button => button.addEventListener('click', () => { page = Number(button.dataset.page); load(); }));
        target.setAttribute('aria-busy', 'false');
      } catch (error) { if (id === sequence) showError(target, error, load); }
    }
    let timeout;
    form.addEventListener('input', () => { clearTimeout(timeout); page = 1; timeout = setTimeout(load, 300); });
    form.addEventListener('submit', event => { event.preventDefault(); clearTimeout(timeout); page = 1; load(); });
    form.addEventListener('reset', () => { page = 1; setTimeout(load, 0); });
    await load();
  }

  function initApplicationForm() {
    const form = $('#application-form');
    form?.addEventListener('submit', async event => {
      event.preventDefault();
      const button = $('[type="submit"]', form);
      const errorBox = $('#form-error');
      errorBox.hidden = true; busy(button, true);
      const data = Object.fromEntries(new FormData(form));
      data.resume_id = data.resume_id ? Number(data.resume_id) : null;
      data.deadline = data.deadline || null;
      try {
        const item = await api('/api/applications' + (form.dataset.id ? '/' + form.dataset.id : ''), {method: form.dataset.id ? 'PATCH' : 'POST', body: data});
        location.assign('/applications/' + item.id);
      } catch (error) { errorBox.textContent = error.message; errorBox.hidden = false; errorBox.focus(); busy(button, false); }
    });
    $$('[data-delete-application]').forEach(button => button.addEventListener('click', async () => {
      if (!await confirmDelete('This application and its interviews will be permanently deleted. Its activity history will remain.')) return;
      busy(button, true);
      try { await api('/api/applications/' + button.dataset.deleteApplication, {method: 'DELETE'}); location.assign('/applications'); }
      catch (error) { toast(error.message, true); busy(button, false); }
    }));
  }

  async function initBoard() {
    const target = $('#kanban-board');
    if (!target) return;
    let dragged = null;
    let saving = false;
    async function changeStatus(id, status) {
      if (saving) return;
      saving = true;
      target.setAttribute('aria-busy', 'true');
      try {
        await api('/api/applications/' + id, {method: 'PATCH', body: {status}});
        toast(`Application moved to ${status}.`);
      } catch (error) { toast(error.message, true); }
      finally { saving = false; await load(); }
    }
    async function load() {
      try {
        const data = await api('/api/board');
        $('#board-count').textContent = `${data.items.length} tracked`;
        target.innerHTML = statuses.map((status, index) => {
          const items = data.items.filter(item => item.status === status);
          return `<section class="kanban-column" data-status="${status}" aria-label="${status}"><h2 class="kanban-column-title"><i class="legend-dot dot-${index}"></i>${status}<span class="column-count">${items.length}</span></h2><div class="kanban-cards">${items.length ? items.map(item => `<article class="kanban-card" draggable="true" data-id="${item.id}"><div class="kanban-card-top"><span class="company-avatar avatar-tone-${index % 4}">${esc(item.company[0].toUpperCase())}</span><strong>${esc(item.company)}</strong></div><a href="/applications/${item.id}"><h3>${esc(item.job_title)}</h3></a><p class="card-meta">${esc(item.location || 'Location not specified')} · ${esc(item.work_mode)}</p><label class="visually-hidden" for="card-status-${item.id}">Status for ${esc(item.company)} ${esc(item.job_title)}</label><select id="card-status-${item.id}" class="form-select" data-card-status="${item.id}">${statuses.map(option => `<option ${option === item.status ? 'selected' : ''}>${option}</option>`).join('')}</select><div class="kanban-card-bottom"><span>${date(item.application_date)}</span><a href="/applications/${item.id}" aria-label="View ${esc(item.company)} application">View →</a></div></article>`).join('') : '<div class="column-empty">Room for what’s next</div>'}</div></section>`;
        }).join('');
        $$('[data-card-status]', target).forEach(select => select.addEventListener('change', () => { select.disabled = true; changeStatus(Number(select.dataset.cardStatus), select.value); }));
        $$('.kanban-card', target).forEach(card => {
          card.addEventListener('dragstart', event => {
            if (saving) { event.preventDefault(); return; }
            dragged = Number(card.dataset.id);
            event.dataTransfer.setData('text/plain', String(dragged));
            event.dataTransfer.effectAllowed = 'move'; card.classList.add('dragging');
          });
          card.addEventListener('dragend', () => { card.classList.remove('dragging'); dragged = null; $$('.drag-over').forEach(column => column.classList.remove('drag-over')); });
        });
        $$('.kanban-column', target).forEach(column => {
          column.addEventListener('dragover', event => { if (dragged && !saving) { event.preventDefault(); event.dataTransfer.dropEffect = 'move'; column.classList.add('drag-over'); } });
          column.addEventListener('dragleave', event => { if (!column.contains(event.relatedTarget)) column.classList.remove('drag-over'); });
          column.addEventListener('drop', event => { event.preventDefault(); column.classList.remove('drag-over'); if (dragged && !saving) changeStatus(dragged, column.dataset.status); });
        });
        target.setAttribute('aria-busy', 'false');
      } catch (error) { showError(target, error, load); }
    }
    await load();
  }

  async function initInterviews() {
    const target = $('#interview-list');
    if (!target) return;
    const dialog = $('#interview-dialog');
    const form = $('#interview-form');
    let items = [];
    let month = new Date(); month.setDate(1);
    let selectedDay = null;
    function renderCalendar() {
      $('#calendar-month').textContent = month.toLocaleDateString(undefined, {month: 'long', year: 'numeric'});
      const startOffset = (month.getDay() + 6) % 7;
      const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
      const now = dateKey(new Date());
      const scheduled = items.filter(item => !item.completed).map(item => dateKey(new Date(item.scheduled_at)));
      let html = ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map(day => `<span class="calendar-weekday">${day}</span>`).join('') + '<span></span>'.repeat(startOffset);
      for (let day = 1; day <= days; day++) {
        const key = dateKey(new Date(month.getFullYear(), month.getMonth(), day));
        const count = scheduled.filter(value => value === key).length;
        html += `<button class="calendar-day ${key === now ? 'today' : ''} ${count ? 'has-event' : ''} ${key === selectedDay ? 'selected' : ''}" data-day="${key}" aria-label="${date(key)}${count ? `, ${count} interviews` : ''}" aria-pressed="${key === selectedDay}">${day}</button>`;
      }
      $('#interview-calendar').innerHTML = html;
      $$('[data-day]').forEach(button => button.addEventListener('click', () => { selectedDay = button.dataset.day === selectedDay ? null : button.dataset.day; render(); }));
    }
    function edit(item = null) {
      form.reset(); $('#interview-error').hidden = true;
      $('#interview-id').value = item?.id || '';
      $('#interview-dialog-title').textContent = item ? 'Edit interview' : 'Schedule an interview';
      if (item) {
        for (const name of ['application_id', 'title', 'duration_minutes', 'location', 'preparation_notes']) form.elements[name].value = item[name];
        const local = new Date(item.scheduled_at);
        form.elements.scheduled_at.value = `${dateKey(local)}T${String(local.getHours()).padStart(2, '0')}:${String(local.getMinutes()).padStart(2, '0')}`;
      }
      dialog.showModal();
    }
    function render() {
      renderCalendar();
      const showCompleted = $('#show-completed').checked;
      const filtered = items.filter(item => (showCompleted || !item.completed) && (!selectedDay || dateKey(new Date(item.scheduled_at)) === selectedDay));
      target.innerHTML = (selectedDay ? `<div class="day-filter"><span>Showing ${date(selectedDay)}</span><button class="btn btn-light" id="clear-day">Show all dates</button></div>` : '') + (filtered.length ? filtered.map(item => `<article class="interview-card ${item.completed ? 'completed' : ''}"><div class="interview-card-header"><span class="company-avatar">${esc(item.company[0].toUpperCase())}</span><div><h3>${esc(item.title)}</h3><p><a href="/applications/${item.application_id}">${esc(item.company)}</a> · ${esc(item.job_title)}</p></div><div class="interview-card-actions"><button class="icon-button" data-edit="${item.id}" aria-label="Edit ${esc(item.title)}">✎</button><button class="icon-button" data-delete="${item.id}" aria-label="Delete ${esc(item.title)}">×</button></div></div><div class="interview-meta"><span>${datetime(item.scheduled_at)}</span><span>${item.duration_minutes} minutes</span>${item.location ? `<span>${esc(item.location)}</span>` : ''}${!item.completed && new Date(item.scheduled_at) < new Date() ? '<span class="text-warning">Past due — update completion</span>' : ''}</div>${item.preparation_notes ? `<div class="interview-notes">${esc(item.preparation_notes)}</div>` : ''}<label class="interview-completion"><input type="checkbox" class="form-check-input m-0" data-complete="${item.id}" ${item.completed ? 'checked' : ''}> Interview completed</label></article>`).join('') : empty('A little room for possibility', 'No interviews in this view. Schedule a conversation or choose another date.'));
      $('#clear-day')?.addEventListener('click', () => { selectedDay = null; render(); });
      $$('[data-edit]', target).forEach(button => button.addEventListener('click', () => edit(items.find(item => item.id === Number(button.dataset.edit)))));
      $$('[data-delete]', target).forEach(button => button.addEventListener('click', async () => {
        if (!await confirmDelete('This interview and its preparation notes will be permanently deleted.')) return;
        try { await api('/api/interviews/' + button.dataset.delete, {method: 'DELETE'}); toast('Interview deleted.'); await load(); }
        catch (error) { toast(error.message, true); }
      }));
      $$('[data-complete]', target).forEach(input => input.addEventListener('change', async () => {
        input.disabled = true;
        try { await api('/api/interviews/' + input.dataset.complete, {method: 'PATCH', body: {completed: input.checked}}); toast(input.checked ? 'Interview marked complete.' : 'Interview reopened.'); await load(); }
        catch (error) { input.checked = !input.checked; toast(error.message, true); }
        finally { input.disabled = false; }
      }));
    }
    async function load() {
      try { items = (await api('/api/interviews')).items; render(); }
      catch (error) { showError(target, error, load); }
    }
    $('#show-completed').addEventListener('change', render);
    $('#new-interview').addEventListener('click', () => edit());
    $('#close-interview').addEventListener('click', () => dialog.close());
    $('#calendar-prev').addEventListener('click', () => { month.setMonth(month.getMonth() - 1); renderCalendar(); });
    $('#calendar-next').addEventListener('click', () => { month.setMonth(month.getMonth() + 1); renderCalendar(); });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const button = $('[type="submit"]', form); busy(button, true); $('#interview-error').hidden = true;
      const data = Object.fromEntries(new FormData(form));
      data.application_id = Number(data.application_id);
      data.duration_minutes = Number(data.duration_minutes);
      const id = $('#interview-id').value;
      try {
        data.scheduled_at = new Date(data.scheduled_at).toISOString();
        await api('/api/interviews' + (id ? '/' + id : ''), {method: id ? 'PATCH' : 'POST', body: data});
        dialog.close(); toast('Interview saved. You’re one step closer.'); await load();
      } catch (error) { $('#interview-error').textContent = error.message; $('#interview-error').hidden = false; }
      finally { busy(button, false); }
    });
    await load();
  }

  async function initResumes() {
    const form = $('#resume-upload');
    if (!form) return;
    const target = $('#resume-list');
    async function load() {
      try {
        const {items} = await api('/api/resumes');
        target.innerHTML = items.length ? items.map(item => `<article class="panel resume-card"><span class="stat-icon tone-purple">PDF</span><h3>${esc(item.name)}</h3><p>${(item.size / 1024).toFixed(1)} KB · ${date(item.created_at)}</p><div class="resume-actions"><a class="btn btn-light" href="/api/resumes/${item.id}/file" target="_blank" rel="noopener">View</a><a class="btn btn-light" href="/api/resumes/${item.id}/file?download=1">Download ↓</a><button class="icon-button" data-delete-resume="${item.id}" aria-label="Delete ${esc(item.name)}">×</button></div></article>`).join('') : empty('Your best introduction belongs here', 'Upload a PDF version and attach it to the right opportunity.');
        $$('[data-delete-resume]', target).forEach(button => button.addEventListener('click', async () => {
          if (!await confirmDelete('This resume will be deleted and detached from applications that use it.')) return;
          try { await api('/api/resumes/' + button.dataset.deleteResume, {method: 'DELETE'}); toast('Resume deleted.'); await load(); }
          catch (error) { toast(error.message, true); }
        }));
      } catch (error) { showError(target, error, load); }
    }
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const file = $('#resume-file').files[0];
      if (!file || !file.name.toLowerCase().endsWith('.pdf') || file.size > 5 * 1024 * 1024) { toast('Choose a PDF file of 5 MB or smaller.', true); return; }
      const button = $('[type="submit"]', form); busy(button, true);
      try { await api('/api/resumes', {method: 'POST', body: new FormData(form)}); form.reset(); toast('Resume added to your library.'); await load(); }
      catch (error) { toast(error.message, true); }
      finally { busy(button, false); }
    });
    await load();
  }

  async function initActivity() {
    const target = $('#activity-list');
    if (!target) return;
    let page = 1;
    async function load() {
      try {
        const data = await api('/api/activity?page=' + page);
        target.innerHTML = data.items.length ? data.items.map(item => `<article class="activity-item"><span class="activity-symbol">${item.action.includes('deleted') ? '−' : item.action.includes('created') ? '+' : '↗'}</span><div><p>${esc(item.message)}</p><small>${datetime(item.created_at)} · ${esc(item.action.replaceAll('.', ' / '))}</small></div></article>`).join('') : empty('Your story starts with the first step', 'Your application changes will appear here as you go.');
        target.insertAdjacentHTML('beforeend', `<div class="table-footer"><span>${data.total} activities</span><div class="pagination-controls"><button class="btn btn-light" id="activity-prev" ${page <= 1 ? 'disabled' : ''}>← Previous</button><span>${data.pages ? page : 0} / ${data.pages}</span><button class="btn btn-light" id="activity-next" ${page >= data.pages ? 'disabled' : ''}>Next →</button></div></div>`);
        $('#activity-prev').addEventListener('click', () => { page--; load(); });
        $('#activity-next').addEventListener('click', () => { page++; load(); });
      } catch (error) { showError(target, error, load); }
    }
    await load();
  }

  async function initNotifications() {
    const target = $('#notification-list');
    if (!target) return;
    async function load() {
      try {
        const {items} = await api('/api/notifications');
        target.innerHTML = items.length ? items.map(item => `<article class="notification-item ${item.read ? '' : 'unread'}"><span class="activity-symbol">↗</span><div><p>${esc(item.message)}</p><small>${datetime(item.created_at)} · ${item.read ? 'Read' : 'Unread'}</small></div><div class="notification-actions"><a class="text-link" href="${esc(item.link)}">View details →</a><button class="btn btn-light" data-read="${item.id}" data-state="${!item.read}">${item.read ? 'Mark unread' : 'Mark read'}</button></div></article>`).join('') : empty('All clear for now', 'Upcoming interviews and saved job deadlines will appear here automatically.');
        $$('[data-read]', target).forEach(button => button.addEventListener('click', async () => {
          button.disabled = true;
          try { await api('/api/notifications/' + button.dataset.read, {method: 'PATCH', body: {read: button.dataset.state === 'true'}}); await load(); }
          catch (error) { button.disabled = false; toast(error.message, true); }
        }));
        // Keep the global unread indicators consistent after a read/unread change.
        const unread = items.filter(item => !item.read).length;
        const link = $('.nav-link[href="/notifications"]');
        $('.count-badge', link || document)?.remove();
        if (link && unread) link.insertAdjacentHTML('beforeend', `<span class="count-badge">${unread}</span>`);
        const bell = $('.notification-button');
        if (bell) { bell.setAttribute('aria-label', `Reminders, ${unread} unread`); $('.notification-dot', bell)?.remove(); if (unread) bell.insertAdjacentHTML('beforeend', '<span class="notification-dot"></span>'); }
      } catch (error) { showError(target, error, load); }
    }
    await load();
  }

  $('#print-report')?.addEventListener('click', () => window.print());
  initApplicationForm();
  for (const init of [initDashboard, initApplications, initBoard, initInterviews, initResumes, initActivity, initNotifications]) {
    init().catch(error => toast(error.message, true));
  }
})();
