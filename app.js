/* app.js — Kudos System Frontend */

// ─── State ────────────────────────────────────────────────────────────────
let currentUser = null;
let allUsers    = [];
let feedPage    = 1;
let feedHasMore = false;

// ─── DOM helpers ─────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

function showPage(name) {
  document.querySelectorAll('.page').forEach(p => p.classList.add('hidden'));
  $(`page-${name}`).classList.remove('hidden');
}

function showToast(msg, type = '') {
  const t = $('toast');
  t.textContent = msg;
  t.className = `toast${type ? ' toast-' + type : ''}`;
  t.classList.remove('hidden');
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add('hidden'), 3200);
}

function escHtml(str) {
  return str
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function timeAgo(isoString) {
  const diff = (Date.now() - new Date(isoString + 'Z').getTime()) / 1000;
  if (diff < 60)   return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

function initials(name) {
  return name.split(/\s+/).map(w => w[0]).join('').toUpperCase().slice(0, 2);
}

// ─── API ─────────────────────────────────────────────────────────────────
async function api(method, path, body) {
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
  };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  const json = await res.json();
  return { ok: res.ok, status: res.status, ...json };
}

// ─── Auth ─────────────────────────────────────────────────────────────────
async function checkSession() {
  const r = await api('GET', '/api/auth/me');
  if (r.ok) {
    currentUser = r.data;
    afterLogin();
  } else {
    showPage('login');
  }
}

function afterLogin() {
  $('topbar-user').textContent = currentUser.username;
  if (currentUser.is_admin) $('admin-link').classList.remove('hidden');

  if (window.location.pathname.startsWith('/admin')) {
    if (!currentUser.is_admin) { window.location = '/'; return; }
    showPage('admin');
    loadAdminTable();
  } else {
    showPage('dashboard');
    loadUsers();
    loadFeed(true);
  }
}

$('login-form').addEventListener('submit', async e => {
  e.preventDefault();
  $('login-error').classList.add('hidden');
  const btn = $('login-btn');
  btn.disabled = true;
  btn.textContent = 'Signing in…';

  const r = await api('POST', '/api/auth/login', {
    username: $('username').value.trim(),
    password: $('password').value,
  });

  btn.disabled = false;
  btn.textContent = 'Sign in';

  if (r.ok) {
    currentUser = r.data;
    afterLogin();
  } else {
    $('login-error').textContent = r.error?.message || 'Login failed';
    $('login-error').classList.remove('hidden');
  }
});

async function doLogout() {
  await api('POST', '/api/auth/logout');
  currentUser = null;
  allUsers = [];
  feedPage = 1;
  $('kudos-feed').innerHTML = '';
  showPage('login');
}
$('logout-btn').addEventListener('click', doLogout);
$('admin-logout-btn').addEventListener('click', doLogout);

// ─── Users dropdown ───────────────────────────────────────────────────────
async function loadUsers() {
  const r = await api('GET', '/api/users');
  if (r.ok) allUsers = r.data;
}

const recipientSearch = $('recipient-search');
const dropdown        = $('recipient-dropdown');
const recipientIdInput = $('recipient-id');

recipientSearch.addEventListener('input', () => {
  const q = recipientSearch.value.toLowerCase();
  recipientIdInput.value = '';
  const filtered = q ? allUsers.filter(u => u.username.toLowerCase().includes(q)) : allUsers;

  if (filtered.length === 0 || q === '') {
    dropdown.classList.add('hidden');
    return;
  }

  dropdown.innerHTML = filtered.slice(0, 8).map(u =>
    `<li data-id="${u.id}" data-name="${escHtml(u.username)}">${escHtml(u.username)}</li>`
  ).join('');
  dropdown.classList.remove('hidden');
});

dropdown.addEventListener('click', e => {
  const li = e.target.closest('li');
  if (!li) return;
  recipientIdInput.value   = li.dataset.id;
  recipientSearch.value    = li.dataset.name;
  dropdown.classList.add('hidden');
  $('recipient-error').classList.add('hidden');
});

document.addEventListener('click', e => {
  if (!e.target.closest('.select-wrap')) dropdown.classList.add('hidden');
});

// ─── Kudos form ───────────────────────────────────────────────────────────
const textarea  = $('kudos-message');
const charCount = $('char-count');

textarea.addEventListener('input', () => {
  const len = textarea.value.length;
  charCount.textContent = len;
  charCount.classList.toggle('warn', len > 450);
});

$('kudos-form').addEventListener('submit', async e => {
  e.preventDefault();

  // Validate
  let valid = true;
  if (!recipientIdInput.value) {
    $('recipient-error').classList.remove('hidden');
    valid = false;
  }
  const msg = textarea.value.trim();
  if (!msg) {
    $('message-error').textContent = 'Message cannot be empty.';
    $('message-error').classList.remove('hidden');
    valid = false;
  } else if (msg.length > 500) {
    $('message-error').textContent = 'Message must be 500 characters or fewer.';
    $('message-error').classList.remove('hidden');
    valid = false;
  }
  if (!valid) return;

  $('message-error').classList.add('hidden');

  const btn = $('submit-btn');
  btn.disabled = true;
  btn.textContent = 'Sending…';

  const r = await api('POST', '/api/kudos', {
    recipient_id: parseInt(recipientIdInput.value),
    message: msg,
  });

  btn.disabled = false;
  btn.textContent = 'Send kudos ✦';

  if (r.ok) {
    // Reset form
    recipientSearch.value   = '';
    recipientIdInput.value  = '';
    textarea.value          = '';
    charCount.textContent   = '0';
    showToast('Kudos sent! ✦', 'success');
    prependCard(r.data);
    $('feed-empty').classList.add('hidden');
  } else {
    showToast(r.error?.message || 'Something went wrong. Please try again.', 'error');
  }
});

// ─── Feed ─────────────────────────────────────────────────────────────────
function buildCard(k) {
  const div = document.createElement('div');
  div.className = 'kudos-card';
  div.innerHTML = `
    <div class="card-header">
      <div class="avatar">${initials(k.sender)}</div>
      <div class="card-meta">
        <div class="card-names">
          <span class="sender">${escHtml(k.sender)}</span>
          <span class="arrow">→</span>
          <span class="recipient">${escHtml(k.recipient)}</span>
        </div>
        <div class="card-time">${timeAgo(k.created_at)}</div>
      </div>
      <span class="card-star">✦</span>
    </div>
    <p class="card-message">${escHtml(k.message)}</p>
  `;
  return div;
}

function prependCard(k) {
  const feed = $('kudos-feed');
  feed.insertBefore(buildCard(k), feed.firstChild);
}

async function loadFeed(reset = false) {
  if (reset) {
    feedPage = 1;
    $('kudos-feed').innerHTML = '';
  }

  const r = await api('GET', `/api/kudos?page=${feedPage}&per_page=20`);
  if (!r.ok) { showToast('Could not load feed.', 'error'); return; }

  const { kudos, has_more } = r.data;
  feedHasMore = has_more;

  if (kudos.length === 0 && feedPage === 1) {
    $('feed-empty').classList.remove('hidden');
  }

  const feed = $('kudos-feed');
  kudos.forEach(k => feed.appendChild(buildCard(k)));

  $('load-more-btn').classList.toggle('hidden', !has_more);
}

$('load-more-btn').addEventListener('click', () => {
  feedPage++;
  loadFeed();
});

// ─── Admin panel ──────────────────────────────────────────────────────────
async function loadAdminTable() {
  const r = await api('GET', '/api/admin/kudos');
  if (!r.ok) { showToast('Failed to load kudos.', 'error'); return; }

  const kudos = r.data;
  const tbody = $('admin-tbody');
  tbody.innerHTML = '';

  if (kudos.length === 0) {
    $('admin-empty').classList.remove('hidden');
    return;
  }

  kudos.forEach(k => {
    const tr = document.createElement('tr');
    tr.id = `row-${k.id}`;
    tr.innerHTML = `
      <td>${escHtml(k.sender)}</td>
      <td>${escHtml(k.recipient)}</td>
      <td style="max-width:260px;word-break:break-word">${escHtml(k.message)}</td>
      <td style="white-space:nowrap">${new Date(k.created_at + 'Z').toLocaleDateString()}</td>
      <td>
        <span class="status-badge ${k.is_visible ? 'status-visible' : 'status-hidden'}">
          ${k.is_visible ? 'Visible' : 'Hidden'}
        </span>
      </td>
      <td style="font-size:12px;color:var(--text-muted)">
        ${k.moderated_by ? escHtml(k.moderated_by) : '—'}
      </td>
      <td>
        <div class="action-btns">
          <button class="btn btn-ghost btn-sm"
            onclick="toggleVisibility(${k.id}, ${!k.is_visible})">
            ${k.is_visible ? 'Hide' : 'Unhide'}
          </button>
          <button class="btn btn-danger btn-sm"
            onclick="confirmDelete(${k.id})">Delete</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

async function toggleVisibility(id, makeVisible) {
  const r = await api('PATCH', `/api/admin/kudos/${id}`, {
    is_visible: makeVisible,
    reason: makeVisible ? 'Restored by admin' : 'Hidden by admin',
  });
  if (r.ok) {
    showToast(makeVisible ? 'Kudos restored.' : 'Kudos hidden.', 'success');
    loadAdminTable();
  } else {
    showToast(r.error?.message || 'Action failed.', 'error');
  }
}

// Modal
let _pendingDeleteId = null;

function confirmDelete(id) {
  _pendingDeleteId = id;
  $('modal-msg').textContent = 'Permanently delete this kudos? This cannot be undone.';
  $('modal-overlay').classList.remove('hidden');
}

$('modal-cancel').addEventListener('click', () => {
  $('modal-overlay').classList.add('hidden');
  _pendingDeleteId = null;
});

$('modal-confirm').addEventListener('click', async () => {
  $('modal-overlay').classList.add('hidden');
  if (!_pendingDeleteId) return;

  const r = await api('DELETE', `/api/admin/kudos/${_pendingDeleteId}`);
  _pendingDeleteId = null;

  if (r.ok) {
    showToast('Kudos deleted.', 'success');
    loadAdminTable();
  } else {
    showToast(r.error?.message || 'Delete failed.', 'error');
  }
});

// Close modal on overlay click
$('modal-overlay').addEventListener('click', e => {
  if (e.target === $('modal-overlay')) {
    $('modal-overlay').classList.add('hidden');
    _pendingDeleteId = null;
  }
});

// ─── Boot ─────────────────────────────────────────────────────────────────
checkSession();
