// ============================================================
//  WHM Nation — app.js
// ============================================================

// --- Auth-aware Fetch (auto-redirect on 401) ---
async function authFetch(url, options = {}) {
    const res = await fetch(url, options);
    if (res.status === 401) {
        window.location.href = '/login';
        throw new Error('Session expired');
    }
    return res;
}

// --- Logout ---
async function logout() {
    try {
        await fetch('/api/auth/logout', { method: 'POST' });
    } catch (e) { /* ignore */ }
    window.location.href = '/login';
}

// --- Toast Notifications ---
function showToast(message, type = 'success') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(30px)';
        toast.style.transition = 'all 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

// --- Load & Render Hosts ---
async function loadHosts() {
    try {
        const res = await authFetch('/api/hosts');
        const data = await res.json();

        const tbody = document.getElementById('hosts-body');
        const empty = document.getElementById('empty-state');
        const countBadge = document.getElementById('host-count');
        const statTotal = document.getElementById('stat-total');

        statTotal.textContent = data.length;
        countBadge.textContent = `${data.length} host${data.length !== 1 ? 's' : ''}`;

        if (data.length === 0) {
            tbody.innerHTML = '';
            empty.style.display = 'block';
            return;
        }

        empty.style.display = 'none';

        let html = '';
        data.forEach((item, idx) => {
            const tokenShort = item.token
                ? item.token.substring(0, 8) + '••••'
                : '—';

            html += `
            <tr>
                <td data-label="#">${idx + 1}</td>
                <td data-label="Name">
                    <span class="host-name">${escapeHtml(item.name)}</span>
                </td>
                <td data-label="Host">
                    <span class="host-address">${escapeHtml(item.host)}</span>
                </td>
                <td data-label="Token">
                    <span class="host-token" title="${escapeHtml(item.token)}">${tokenShort}</span>
                </td>
                <td data-label="Actions">
                    <div class="action-btns">
                        <button class="btn-nation btn-whm btn-sm" onclick="loginWHM(${item.id})">WHM</button>
                        <button class="btn-nation btn-cpanel btn-sm" onclick="promptCPanel(${item.id})">cPanel</button>
                        <button class="btn-nation btn-accounts btn-sm" onclick="listAccounts(${item.id}, '${escapeHtml(item.name)}')">Accounts</button>
                        <button class="btn-nation btn-delete btn-sm" onclick="deleteHost(${item.id})">Delete</button>
                    </div>
                </td>
            </tr>`;
        });

        tbody.innerHTML = html;
    } catch (e) {
        showToast('Failed to load hosts', 'error');
    }
}

// --- Add Host ---
async function addHost() {
    const nameEl = document.getElementById('input-name');
    const hostEl = document.getElementById('input-host');
    const tokenEl = document.getElementById('input-token');

    const name = nameEl.value.trim();
    const host = hostEl.value.trim();
    const token = tokenEl.value.trim();

    if (!name || !host || !token) {
        showToast('Please fill all fields', 'error');
        return;
    }

    try {
        const res = await authFetch('/api/hosts', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, host, token })
        });

        const data = await res.json();

        if (data.success) {
            nameEl.value = '';
            hostEl.value = '';
            tokenEl.value = '';
            showToast(`Server "${name}" added`);
            loadHosts();
        } else {
            showToast('Failed to add server', 'error');
        }
    } catch (e) {
        showToast('Network error', 'error');
    }
}

// --- Delete Host ---
async function deleteHost(id) {
    if (!confirm('Delete this server?')) return;

    try {
        const res = await authFetch('/api/hosts/' + id, { method: 'DELETE' });
        const data = await res.json();

        if (data.success) {
            showToast('Server removed');
            loadHosts();
        } else {
            showToast('Delete failed', 'error');
        }
    } catch (e) {
        showToast('Network error', 'error');
    }
}

// --- Login WHM ---
async function loginWHM(id) {
    showToast('Opening WHM session...');

    try {
        const res = await authFetch('/api/login/whm/' + id);
        const data = await res.json();

        if (data.success && data.url) {
            window.open(data.url, '_blank');
        } else {
            showToast(data.error || 'Login failed', 'error');
        }
    } catch (e) {
        showToast('Connection failed', 'error');
    }
}

// --- Login cPanel (prompt) ---
function promptCPanel(id) {
    const username = prompt('Enter cPanel username:');
    if (!username || !username.trim()) return;
    loginCPanel(id, username.trim());
}

async function loginCPanel(id, username) {
    showToast(`Opening cPanel for ${username}...`);

    try {
        const res = await authFetch(`/api/login/cpanel/${id}/${encodeURIComponent(username)}`);
        const data = await res.json();

        if (data.success && data.url) {
            window.open(data.url, '_blank');
        } else {
            showToast(data.error || 'Login failed', 'error');
        }
    } catch (e) {
        showToast('Connection failed', 'error');
    }
}

// --- List Accounts (modal) ---
let currentModalHostId = null;

async function listAccounts(hostId, hostName) {
    currentModalHostId = hostId;

    const modal = document.getElementById('modal-accounts');
    const title = document.getElementById('modal-title');
    const count = document.getElementById('modal-count');
    const body = document.getElementById('modal-body');

    title.textContent = `Accounts — ${hostName}`;
    count.textContent = 'Loading...';
    body.innerHTML = `
        <div class="loading-state">
            <div class="spinner"></div>
            <p>Fetching accounts...</p>
        </div>`;

    modal.classList.add('active');

    try {
        const res = await authFetch('/api/listaccts/' + hostId);
        const data = await res.json();

        if (data.error) {
            body.innerHTML = `
                <div class="loading-state" style="color:var(--accent-red)">
                    <p>Error: ${escapeHtml(data.error)}</p>
                </div>`;
            count.textContent = 'Error';
            return;
        }

        const accounts = data.accounts || [];
        count.textContent = `${accounts.length} account${accounts.length !== 1 ? 's' : ''}`;

        if (accounts.length === 0) {
            body.innerHTML = `
                <div class="loading-state">
                    <p>No accounts found on this server.</p>
                </div>`;
            return;
        }

        let tableHtml = `
            <table class="acct-table">
                <thead>
                    <tr>
                        <th>#</th>
                        <th>Domain</th>
                        <th>User</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>`;

        accounts.forEach((acct, idx) => {
            tableHtml += `
                <tr>
                    <td>${idx + 1}</td>
                    <td><span class="acct-domain">${escapeHtml(acct.domain)}</span></td>
                    <td><span class="acct-user">${escapeHtml(acct.user)}</span></td>
                    <td>
                        <button class="acct-login-btn" onclick="loginCPanel(${hostId}, '${escapeHtml(acct.user)}')">
                            cPanel ↗
                        </button>
                    </td>
                </tr>`;
        });

        tableHtml += '</tbody></table>';
        body.innerHTML = tableHtml;

    } catch (e) {
        body.innerHTML = `
            <div class="loading-state" style="color:var(--accent-red)">
                <p>Connection failed</p>
            </div>`;
        count.textContent = 'Error';
    }
}

function closeModal() {
    document.getElementById('modal-accounts').classList.remove('active');
    currentModalHostId = null;
}

// Close modal on backdrop click
document.getElementById('modal-accounts').addEventListener('click', function (e) {
    if (e.target === this) closeModal();
});

document.getElementById('modal-password').addEventListener('click', function (e) {
    if (e.target === this) closePasswordModal();
});

// Close modals on Escape
document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
        closeModal();
        closePasswordModal();
    }
});

// --- Change Password ---
function openChangePassword() {
    document.getElementById('pw-current').value = '';
    document.getElementById('pw-new').value = '';
    document.getElementById('pw-confirm').value = '';
    document.getElementById('modal-password').classList.add('active');
    document.getElementById('pw-current').focus();
}

function closePasswordModal() {
    document.getElementById('modal-password').classList.remove('active');
}

async function submitChangePassword() {
    const current = document.getElementById('pw-current').value;
    const newPw = document.getElementById('pw-new').value;
    const confirm = document.getElementById('pw-confirm').value;

    if (!current || !newPw || !confirm) {
        showToast('Please fill all fields', 'error');
        return;
    }

    if (newPw !== confirm) {
        showToast('New passwords do not match', 'error');
        return;
    }

    if (newPw.length < 4) {
        showToast('Password must be at least 4 characters', 'error');
        return;
    }

    try {
        const res = await authFetch('/api/auth/change-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                current_password: current,
                new_password: newPw
            })
        });

        const data = await res.json();

        if (data.success) {
            showToast('Password updated successfully');
            closePasswordModal();
        } else {
            showToast(data.error || 'Failed to update password', 'error');
        }
    } catch (e) {
        showToast('Connection failed', 'error');
    }
}

// --- Utility ---
function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

// --- Init ---
loadHosts();