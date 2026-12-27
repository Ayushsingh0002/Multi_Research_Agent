/**
 * main.js — ResearchAI frontend logic
 * Handles: live status polling, settings modal, history panel, report downloads
 */

// ─── Constants ───────────────────────────────────────────────────────────────
const POLL_INTERVAL_MS = 3000;

// ─── State ────────────────────────────────────────────────────────────────────
let pollTimer = null;
let isResearching = false;

// ─── DOM ready ────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    initResearchForm();
    initDownloadButtons();
    initSettingsModal();
    initHistoryPanel();
    startPolling();          // Always poll so status stays live
    loadSettings();
    loadHistory();
});

// ─── Research Form ────────────────────────────────────────────────────────────
function initResearchForm() {
    const form = document.getElementById('researchForm');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const topic = document.getElementById('topicInput').value.trim();
        if (!topic) return;

        setResearchingState(true);
        saveToHistory(topic);
        updateStatusBadge('Starting research…', 'primary');

        try {
            const resp = await fetch('/api/research', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ topic, use_cache: true })
            });
            const data = await resp.json();

            if (resp.status === 200 && data.data) {
                // Cache hit — show results immediately
                renderResults(data.data);
                setResearchingState(false);
                updateProgress(100);
            } else if (resp.status === 202) {
                // Started async — polling will handle the rest
                startPolling();
            } else {
                showError(data.error || 'Failed to start research.');
                setResearchingState(false);
            }
        } catch (err) {
            showError('Network error: ' + err.message);
            setResearchingState(false);
        }
    });
}

// ─── Status Polling ───────────────────────────────────────────────────────────
function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(pollStatus, POLL_INTERVAL_MS);
    pollStatus(); // immediate first check
}

async function pollStatus() {
    try {
        const resp = await fetch('/api/status');
        if (!resp.ok) return;
        const data = await resp.json();

        updateProgress(data.progress || 0);
        updateStatusBadge(data.status || 'Idle', data.progress > 0 && data.progress < 100 ? 'primary' : 'success');
        updateAgentCards(data);

        if ((data.status || "").startsWith("Error:")) {
            setResearchingState(false);
            showError(data.status);
            clearInterval(pollTimer);
        } else if (data.progress === 100) {
            setResearchingState(false);
            fetchAndRenderResults();
            clearInterval(pollTimer);
        } else if (data.progress > 0) {
            setResearchingState(true);
        }
    } catch (_) { /* silently ignore poll errors */ }
}

async function fetchAndRenderResults() {
    try {
        const resp = await fetch('/api/result');
        if (!resp.ok) return;
        const data = await resp.json();
        renderResults(data);
    } catch (_) {}
}

// ─── UI Updaters ─────────────────────────────────────────────────────────────
function updateProgress(pct) {
    const bar = document.getElementById('progressBar');
    const label = document.getElementById('progressLabel');
    if (bar) bar.style.width = pct + '%';
    if (label) label.textContent = pct + '%';
    updateTimeline(pct);
}

function updateTimeline(pct) {
    const steps = [
        { id: 'tl-init',    threshold: 0  },
        { id: 'tl-gather',  threshold: 10 },
        { id: 'tl-analyze', threshold: 50 },
        { id: 'tl-report',  threshold: 85 },
    ];
    steps.forEach(s => {
        const el = document.getElementById(s.id);
        if (!el) return;
        if (pct >= s.threshold) el.classList.add('active');
        else el.classList.remove('active');
    });
}

function updateStatusBadge(text, type) {
    const badge = document.getElementById('statusBadge');
    if (!badge) return;
    badge.textContent = text;
    badge.className = `badge px-3 py-2 align-self-start align-self-md-center bg-${type}-soft text-${type}`;
}

function updateAgentCards(statusData) {
    const p = statusData.progress || 0;
    const agentStates = [
        { id: 'agent-coordinator', active: p > 0 && p < 100,  done: p === 100 },
        { id: 'agent-researcher',  active: p >= 10 && p < 30, done: p >= 30   },
        { id: 'agent-summarizer',  active: p >= 50 && p < 70, done: p >= 70   },
        { id: 'agent-verifier',    active: p >= 70 && p < 85, done: p >= 85   },
        { id: 'agent-reporter',    active: p >= 85 && p < 100,done: p === 100 },
    ];
    agentStates.forEach(a => {
        const dot  = document.querySelector(`#${a.id} .status-dot`);
        const text = document.querySelector(`#${a.id} .agent-status-text`);
        if (!dot || !text) return;
        dot.className  = 'status-dot me-2 ' + (a.done ? 'bg-success' : a.active ? 'bg-warning' : 'bg-secondary');
        text.textContent = a.done ? 'Complete' : a.active ? 'Working' : 'Idle';
    });
}

function setResearchingState(state) {
    isResearching = state;
    const btn  = document.getElementById('startBtn');
    const inp  = document.getElementById('topicInput');
    const sels = document.querySelectorAll('.research-select');
    if (btn) {
        btn.disabled = state;
        btn.innerHTML = state
            ? '<span class="spinner-border spinner-border-sm me-2"></span>Researching…'
            : '<i class="fas fa-search me-2"></i>Start Research';
    }
    if (inp) inp.disabled = state;
    sels.forEach(s => s.disabled = state);
}

function safeSourceUrl(value) {
    try {
        const url = new URL(value);
        return ["https:", "http:"].includes(url.protocol) ? url.href : "#";
    } catch { return "#"; }
}
function renderResults(data) {
    const section = document.getElementById('resultsSection');
    if (!section || !data) return;

    const report     = data.report  || {};
    const insights   = report.insights || [];
    const sources    = data.sources || [];
    const confidence = data.confidence || 0;

    // ── Key Insights list ─────────────────────────────────────────────────
    const insightList = document.getElementById('insightList');
    if (insightList) {
        const items = Array.isArray(insights)
            ? insights
            : (insights + '').split('\n').map(l => l.replace(/^[\-\*\•\d\.]+\s*/, '').trim()).filter(Boolean);
        insightList.innerHTML = items.length
            ? items.map(i => `<li class="list-group-item bg-transparent text-white border-secondary px-0">
                <i class="fas fa-check-circle text-primary me-2 small"></i>${escHtml(i)}</li>`).join('')
            : '<li class="list-group-item bg-transparent text-white opacity-50 border-secondary px-0">No insights extracted.</li>';
    }

    // ── Full structured report preview ────────────────────────────────────
    const preview = document.getElementById('reportPreview');
    if (preview) {
        const sections = [
            { label: 'Abstract',              key: 'abstract'          },
            { label: 'Introduction',           key: 'introduction'      },
            { label: 'Key Findings',           key: 'key_findings'      },
            { label: 'Methodology',            key: 'methodology'       },
            { label: 'Challenges',             key: 'challenges'        },
            { label: 'Future Directions',      key: 'future_directions' },
            { label: 'Conclusion',             key: 'conclusion'        },
        ];

        let html = `<h6 class="text-primary fw-bold mb-3">
                      <i class="fas fa-file-contract me-2"></i>${escHtml(report.title || 'Research Report')}
                    </h6>`;

        sections.forEach(s => {
            const val = report[s.key];
            if (!val || (typeof val === 'string' && !val.trim())) return;
            html += `<div class="mb-3">
                       <p class="text-primary fw-semibold mb-1 small text-uppercase">${escHtml(s.label)}</p>
                       <p class="text-white small mb-0" style="line-height:1.6">${escHtml(val)}</p>
                     </div>`;
        });

        // Fallback: show raw findings if structured sections are empty
        if (!report.abstract && !report.introduction && report.findings) {
            html += `<div class="mb-3">
                       <p class="text-primary fw-semibold mb-1 small text-uppercase">Findings</p>
                       <p class="text-white small mb-0" style="line-height:1.6">${escHtml(report.findings)}</p>
                     </div>`;
        }

        preview.innerHTML = html;
    }

    // ── AI Summary (short abstract) ───────────────────────────────────────
    const summary = document.getElementById('aiSummary');
    if (summary) {
        const text = report.abstract || report.findings || 'Research complete.';
        summary.textContent = text.length > 300 ? text.slice(0, 300) + '…' : text;
    }

    // ── Confidence badge ──────────────────────────────────────────────────
    const conf = document.getElementById('confidenceScore');
    if (conf) {
        conf.textContent = data.confidence == null ? 'Unrated' : confidence + '%';
        conf.className = 'badge ' + (
            confidence >= 80 ? 'bg-success-soft text-success' :
            confidence >= 60 ? 'bg-warning-soft text-warning' :
                               'bg-danger-soft text-danger'
        );
    }

    // ── Sources list ──────────────────────────────────────────────────────
    const srcList = document.getElementById('sourcesList');
    if (srcList) {
        srcList.innerHTML = sources.length
            ? sources.map(s =>
                `<li class="mb-2">
                   <i class="fas fa-external-link-alt me-2 text-primary small"></i>
                   <a href="${escHtml(safeSourceUrl(s.url))}" target="_blank" rel="noopener"
                      class="text-white text-decoration-none small">${escHtml(s.title || s.url || 'Source')}</a>
                 </li>`
              ).join('')
            : '<li class="text-white opacity-50 small">No sources recorded.</li>';
    }

    section.classList.remove('d-none');
    section.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ─── Download Buttons ─────────────────────────────────────────────────────────
function initDownloadButtons() {
    const pdfBtn  = document.getElementById('downloadPdf');
    const docxBtn = document.getElementById('downloadDocx');

    if (pdfBtn)  pdfBtn.addEventListener('click',  () => downloadReport('pdf'));
    if (docxBtn) docxBtn.addEventListener('click', () => downloadReport('docx'));
}

function downloadReport(format) {
    const btn = document.getElementById(`download${format.charAt(0).toUpperCase() + format.slice(1)}`);
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>Generating…`;
    }
    // Trigger file download via hidden link
    const a = document.createElement('a');
    a.href = `/api/report?format=${format}`;
    a.download = '';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);

    setTimeout(() => {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = format === 'pdf'
                ? '<i class="fas fa-file-pdf me-2"></i>Download PDF'
                : '<i class="fas fa-file-word me-2"></i>Download DOCX';
        }
    }, 3000);
}

// ─── Settings Modal ───────────────────────────────────────────────────────────
function initSettingsModal() {
    const saveBtn = document.getElementById('saveSettingsBtn');
    if (saveBtn) saveBtn.addEventListener('click', saveSettings);
}

function loadSettings() {
    const saved = JSON.parse(localStorage.getItem('researchai_settings') || '{}');
    const modelSel  = document.getElementById('settingsModel');
    const depthSel  = document.getElementById('settingsDepth');
    const maxRes    = document.getElementById('settingsMaxResults');
    if (modelSel && saved.model)      modelSel.value = saved.model;
    if (depthSel && saved.depth)      depthSel.value = saved.depth;
    if (maxRes   && saved.maxResults) maxRes.value   = saved.maxResults;
}

function saveSettings() {
    const settings = {
        model:      document.getElementById('settingsModel')?.value      || 'mixtral',
        depth:      document.getElementById('settingsDepth')?.value      || 'advanced',
        maxResults: document.getElementById('settingsMaxResults')?.value || '5',
    };
    localStorage.setItem('researchai_settings', JSON.stringify(settings));

    // Apply max results to backend via API
    fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(settings)
    }).catch(() => {}); // best-effort

    // Close modal
    const modal = bootstrap.Modal.getInstance(document.getElementById('settingsModal'));
    if (modal) modal.hide();

    showToast('Settings saved successfully!', 'success');
}

// ─── History Panel ────────────────────────────────────────────────────────────
function initHistoryPanel() {
    const clearBtn = document.getElementById('clearHistoryBtn');
    if (clearBtn) clearBtn.addEventListener('click', clearHistory);
}

function saveToHistory(topic) {
    const history = getHistory();
    const entry = { topic, timestamp: new Date().toISOString(), id: Date.now() };
    history.unshift(entry);
    // Keep last 20 entries
    localStorage.setItem('researchai_history', JSON.stringify(history.slice(0, 20)));
    renderHistoryList();
}

function getHistory() {
    return JSON.parse(localStorage.getItem('researchai_history') || '[]');
}

function loadHistory() {
    renderHistoryList();
}

function renderHistoryList() {
    const list = document.getElementById('historyList');
    if (!list) return;
    const history = getHistory();
    if (!history.length) {
        list.innerHTML = '<p class="text-white opacity-50 small px-2">No research history yet.</p>';
        return;
    }
    list.innerHTML = history.map(h => `
        <div class="history-item d-flex align-items-center justify-content-between p-2 rounded mb-1 cursor-pointer"
             data-topic="${escHtml(h.topic)}" role="button" tabindex="0">
            <div class="overflow-hidden me-2">
                <div class="text-white small fw-semibold text-truncate">${escHtml(h.topic)}</div>
                <div class="text-white opacity-50" style="font-size:0.7rem">${formatDate(h.timestamp)}</div>
            </div>
            <i class="fas fa-chevron-right text-primary opacity-50 flex-shrink-0"></i>
        </div>`).join('');
    list.querySelectorAll('[data-topic]').forEach(item => {
        item.addEventListener('click', () => loadHistoryTopic(item.dataset.topic));
        item.addEventListener('keydown', e => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); loadHistoryTopic(item.dataset.topic); }
        });
    });
}

function loadHistoryTopic(topic) {
    const input = document.getElementById('topicInput');
    if (input) {
        input.value = topic;
        input.focus();
    }
    // Close history panel on mobile
    const offcanvas = bootstrap.Offcanvas.getInstance(document.getElementById('historyOffcanvas'));
    if (offcanvas) offcanvas.hide();
}

function clearHistory() {
    localStorage.removeItem('researchai_history');
    renderHistoryList();
    showToast('History cleared.', 'info');
}

// ─── Toast Notifications ──────────────────────────────────────────────────────
function showToast(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    if (!container) return;
    const id = 'toast-' + Date.now();
    const color = type === 'success' ? 'text-success' : type === 'error' ? 'text-danger' : 'text-info';
    const icon  = type === 'success' ? 'check-circle' : type === 'error' ? 'exclamation-circle' : 'info-circle';
    container.insertAdjacentHTML('beforeend', `
        <div id="${id}" class="toast align-items-center border-0 bg-card-dark" role="alert">
            <div class="d-flex">
                <div class="toast-body text-white">
                    <i class="fas fa-${icon} me-2 ${color}"></i>${escHtml(message)}
                </div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
            </div>
        </div>`);
    const el = document.getElementById(id);
    const toast = new bootstrap.Toast(el, { delay: 3500 });
    toast.show();
    el.addEventListener('hidden.bs.toast', () => el.remove());
}

function showError(msg) {
    showToast(msg, 'error');
    updateStatusBadge('Error', 'danger');
}

// ─── Helpers ──────────────────────────────────────────────────────────────────
function escHtml(str) {
    if (typeof str !== 'string') str = String(str || '');
    return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function formatDate(iso) {
    try {
        return new Date(iso).toLocaleString(undefined, { month:'short', day:'numeric', hour:'2-digit', minute:'2-digit' });
    } catch (_) { return iso; }
}
