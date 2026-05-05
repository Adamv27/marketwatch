const API_URL = 'http://localhost:5000';

const statusEl = document.getElementById('status');
const scraperToggleBtn = document.getElementById('scraper-toggle-btn');
const scraperStatusEl = document.getElementById('scraper-status');
const filingsContainer = document.getElementById('filings-container');

let scraperActive = false;
let statusPollInterval = null;
let filingsRefreshInterval = null;
let currentPage = 'system';
let allFilings = [];
let expandedFilings = new Set();
let scoredFilings = new Set();

const tickerFilter = document.getElementById('ticker-filter');
tickerFilter.addEventListener('input', () => {
    renderFilteredFilings();
});

// Navigation
document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
        btn.classList.add('active');
        currentPage = btn.dataset.page;
        document.getElementById(`page-${currentPage}`).classList.add('active');

        if (currentPage === 'filings') {
            loadStoredFilings();
            startFilingsRefresh();
        } else {
            stopFilingsRefresh();
        }
    });
});

async function checkHealth() {
    try {
        const response = await fetch(`${API_URL}/health`);
        const data = await response.json();
        statusEl.textContent = `Backend: ${data.status}`;
        statusEl.className = 'connected';
    } catch {
        statusEl.textContent = 'Backend: unreachable';
        statusEl.className = 'disconnected';
    }
}

async function checkScraperStatus() {
    try {
        const res = await fetch(`${API_URL}/filings/status`);
        const data = await res.json();
        scraperActive = data.is_active;
        updateToggleButton();
        updateScraperStatus(data);
    } catch {
        scraperStatusEl.textContent = '';
    }
}

async function toggleScraper() {
    scraperToggleBtn.disabled = true;
    const endpoint = scraperActive ? '/filings/stop' : '/filings/start';
    try {
        await fetch(`${API_URL}${endpoint}`, { method: 'POST' });
        await checkScraperStatus();
    } finally {
        scraperToggleBtn.disabled = false;
    }

    if (scraperActive && !statusPollInterval) {
        statusPollInterval = setInterval(checkScraperStatus, 5000);
    } else if (!scraperActive && statusPollInterval) {
        clearInterval(statusPollInterval);
        statusPollInterval = null;
    }
}

function updateToggleButton() {
    scraperToggleBtn.textContent = scraperActive
        ? 'Stop Continuous Scraping'
        : 'Start Continuous Scraping';
}

function updateScraperStatus(data) {
    if (!data.is_active && data.filings_processed === 0) {
        scraperStatusEl.textContent = '';
        return;
    }
    const parts = [`Filings parsed: ${data.filings_processed}`, `Seen: ${data.seen_count}`];
    if (data.errors > 0) parts.push(`Errors: ${data.errors}`);
    if (data.is_active) parts.push('Polling...');
    scraperStatusEl.textContent = parts.join(' | ');
}

function renderFootnoteRefs(footnoteIds) {
    if (!footnoteIds || footnoteIds.length === 0) return '';
    return ` <span class="footnote-refs">[${footnoteIds.join(', ')}]</span>`;
}

function formatTransaction(t) {
    const action = t.transaction_aquired_disposed_code === 'A' ? 'Acquired' : 'Disposed';
    const parts = [
        `<span class="detail-label">Security:</span> ${t.security_title}`,
        `<span class="detail-label">Date:</span> ${t.transaction_date}`,
        `<span class="detail-label">Code:</span> ${t.transaction_code}`,
        `<span class="detail-label">Action:</span> ${action}`,
        `<span class="detail-label">Shares:</span> ${Number(t.transaction_shares).toLocaleString()}`,
        `<span class="detail-label">Price:</span> $${Number(t.transaction_price_per_share).toFixed(2)}`,
        `<span class="detail-label">Shares After:</span> ${Number(t.shares_owned_following_transaction).toLocaleString()}`,
        `<span class="detail-label">Ownership:</span> ${t.ownership_nature}`,
    ];
    if (t.is_equity_swap) parts.push(`<span class="detail-label">Equity Swap:</span> Yes`);
    return parts.join('<br>') + renderFootnoteRefs(t.footnote_ids);
}

function formatDerivativeTransaction(t) {
    const action = t.transaction_aquired_disposed_code === 'A' ? 'Acquired' : 'Disposed';
    const parts = [
        `<span class="detail-label">Security:</span> ${t.security_title}`,
        `<span class="detail-label">Date:</span> ${t.transaction_date}`,
        `<span class="detail-label">Code:</span> ${t.transaction_code}`,
        `<span class="detail-label">Action:</span> ${action}`,
        `<span class="detail-label">Shares:</span> ${Number(t.transaction_shares).toLocaleString()}`,
        `<span class="detail-label">Price:</span> $${Number(t.transaction_price_per_share).toFixed(2)}`,
        `<span class="detail-label">Exercise Price:</span> $${Number(t.conversion_or_exercise_price).toFixed(2)}`,
        `<span class="detail-label">Expiration:</span> ${t.expiration_date}`,
        `<span class="detail-label">Underlying:</span> ${t.underlying_security_title} (${Number(t.underlying_security_shares).toLocaleString()} shares)`,
        `<span class="detail-label">Shares After:</span> ${Number(t.shares_owned_following_transaction).toLocaleString()}`,
        `<span class="detail-label">Ownership:</span> ${t.ownership_nature}`,
    ];
    if (t.is_equity_swap) parts.push(`<span class="detail-label">Equity Swap:</span> Yes`);
    return parts.join('<br>') + renderFootnoteRefs(t.footnote_ids);
}

function renderFilingDetail(f) {
    const doc = f.primary_document;
    const sections = [];

    // Company & Owner
    sections.push(`
        <div class="detail-section">
            <div class="detail-columns">
                <div class="detail-column">
                    <h4>Company</h4>
                    <p>${f.company.company_conformed_name}</p>
                    <p><span class="detail-label">CIK:</span> ${f.company.cik}</p>
                    ${f.company.standard_industrial_classification ? `<p><span class="detail-label">SIC:</span> ${f.company.standard_industrial_classification}</p>` : ''}
                </div>
                <div class="detail-column">
                    <h4>Owner</h4>
                    <p>${f.owner.company_conformed_name}</p>
                    <p><span class="detail-label">CIK:</span> ${f.owner.cik}</p>
                    <p><span class="detail-label">Relationship:</span> ${doc.owner_relationship}</p>
                </div>
            </div>
        </div>
    `);

    // Non-derivative transactions
    const ndTxns = doc.non_derivative_transactions.filter(t => t.transaction_code === 'P' || t.transaction_code === 'S');
    if (ndTxns.length > 0) {
        sections.push(`
            <div class="detail-section">
                <h4>Transactions</h4>
                <div class="detail-transactions">
                    ${ndTxns.map(t => `<div class="detail-transaction">${formatTransaction(t)}</div>`).join('')}
                </div>
            </div>
        `);
    }

    // Derivative transactions
    if (doc.derivative_transactions.length > 0) {
        sections.push(`
            <div class="detail-section">
                <h4>Derivative Transactions</h4>
                <div class="detail-transactions">
                    ${doc.derivative_transactions.map(t => `<div class="detail-transaction">${formatDerivativeTransaction(t)}</div>`).join('')}
                </div>
            </div>
        `);
    }

    // Footnotes
    const footnoteKeys = Object.keys(doc.footnotes || {});
    if (footnoteKeys.length > 0) {
        sections.push(`
            <div class="detail-section">
                <h4>Footnotes</h4>
                ${footnoteKeys.map(k => `<p class="footnote"><span class="footnote-id">${k}:</span> ${doc.footnotes[k]}</p>`).join('')}
            </div>
        `);
    }

    // Score button
    const filingKey = doc.data_url;
    const scoreOpen = scoredFilings.has(filingKey);
    sections.push(`
        <div class="detail-section">
            <button class="score-btn" data-filing-key="${filingKey}" onclick="toggleScoreDetail(this)">${scoreOpen ? 'Hide Score' : 'Show Score'}</button>
            <div class="score-detail" style="display:${scoreOpen ? 'block' : 'none'};"></div>
        </div>
    `);

    // Filing link
    sections.push(`
        <div class="detail-section">
            <a href="${doc.data_url}" target="_blank" class="filing-link">View Original Filing</a>
        </div>
    `);

    return sections.join('');
}

async function toggleScoreDetail(btn) {
    const container = btn.nextElementSibling;
    const key = btn.dataset.filingKey;
    const isOpen = container.style.display !== 'none';
    if (isOpen) {
        container.style.display = 'none';
        btn.textContent = 'Show Score';
        scoredFilings.delete(key);
        return;
    }
    container.style.display = 'block';
    btn.textContent = 'Hide Score';
    scoredFilings.add(key);
    container.innerHTML = '<p>Loading scores...</p>';
    try {
        const res = await fetch(`${API_URL}/filings/score?data_url=${encodeURIComponent(key)}`);
        const scores = await res.json();
        renderScoreContent(container, scores);
    } catch (err) {
        container.innerHTML = `<p class="error">Failed to load scores: ${err.message}</p>`;
    }
}

function renderScoreContent(container, scores) {
    const c = scores.cluster;
    const dirLabel = scores.direction === 'P' ? 'Buy' : scores.direction === 'S' ? 'Sell' : 'None';

    const insiderRows = c.insiders.map(i => {
        const dir = i.direction === 'P' ? 'Buy' : 'Sell';
        const signClass = i.direction === scores.direction ? 'aligned' : 'opposed';
        return `<tr class="insider-${signClass}">
            <td>${i.name}</td>
            <td>${i.role}</td>
            <td>${dir}</td>
            <td>${i.ownership_score.toFixed(2)}</td>
            <td>$${Number(i.volume).toLocaleString()}</td>
            <td>${i.transaction_date || '-'}</td>
        </tr>`;
    }).join('');

    const cv = scores.conviction;

    container.innerHTML = `
        ${scores.dip != null ? `
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${scores.dip.toFixed(3)}</span>
                <span class="score-label">Dip Score</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">Drop from 30-day high at time of purchase</span></div>
            </div>
        </div>` : ''}
        ${scores.rsi != null ? `
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${scores.rsi.toFixed(2)}</span>
                <span class="score-label">RSI (14-day)</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">${scores.rsi < 30 ? 'Oversold' : scores.rsi > 70 ? 'Overbought' : 'Neutral'}</span></div>
            </div>
        </div>` : ''}
        ${scores.macd != null ? `
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${scores.macd.signal}</span>
                <span class="score-label">MACD (12, 26, 9)</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">MACD Line:</span> ${scores.macd.macd_line.toFixed(4)}</div>
                <div><span class="detail-label">Signal Line:</span> ${scores.macd.signal_line.toFixed(4)}</div>
                <div><span class="detail-label">Histogram:</span> ${scores.macd.histogram.toFixed(4)}</div>
                <div><span class="detail-label">Momentum:</span> ${scores.macd.momentum}</div>
            </div>
        </div>` : ''}
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${cv.score.toFixed(3)}</span>
                <span class="score-label">Conviction Score</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">Dollar Volume:</span> $${Number(cv.dollar_volume).toLocaleString()}</div>
                <div><span class="detail-label">Prior Position:</span> $${Number(cv.prior_position_value).toLocaleString()}</div>
                <div><span class="detail-label">Ratio:</span> ${cv.ratio != null ? cv.ratio.toFixed(4) : 'N/A'}</div>
                <div><span class="detail-label">Ownership:</span> ${cv.ownership_score.toFixed(2)}</div>
                <div><span class="detail-label">Shares Before:</span> ${Number(cv.shares_before).toLocaleString()}</div>
                <div><span class="detail-label">Shares After:</span> ${Number(cv.shares_after).toLocaleString()}</div>
                <div><span class="detail-label">VWAP:</span> $${Number(cv.vwap).toLocaleString()}</div>
            </div>
        </div>
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${c.score.toFixed(3)}</span>
                <span class="score-label">Cluster Score</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">Direction:</span> ${dirLabel}</div>
                <div><span class="detail-label">Aligned:</span> ${c.aligned_insiders} insider${c.aligned_insiders !== 1 ? 's' : ''}</div>
                <div><span class="detail-label">Opposed:</span> ${c.opposed_insiders} insider${c.opposed_insiders !== 1 ? 's' : ''}</div>
                <div><span class="detail-label">Weighted Sum:</span> ${c.weighted_sum.toFixed(3)}</div>
                <div><span class="detail-label">Velocity:</span> ${c.velocity.toFixed(3)}</div>
            </div>
        </div>
        ${c.insiders.length > 0 ? `
        <table class="score-insiders-table">
            <thead>
                <tr><th>Insider</th><th>Role</th><th>Direction</th><th>Ownership</th><th>Volume</th><th>Trade Date</th></tr>
            </thead>
            <tbody>${insiderRows}</tbody>
        </table>` : ''}
    `;
}

function renderFilings(filings) {
    if (filings.length === 0) {
        filingsContainer.innerHTML = '<p>No filings found.</p>';
        return;
    }

    const count = document.createElement('p');
    count.className = 'filings-count';
    count.textContent = `${filings.length} filings`;
    filingsContainer.appendChild(count);

    const table = document.createElement('table');
    table.innerHTML = `
        <thead>
            <tr>
                <th></th>
                <th>Company</th>
                <th>Ticker</th>
                <th>Owner</th>
                <th>Relationship</th>
                <th>Transactions</th>
                <th>Accepted</th>
            </tr>
        </thead>
        <tbody>
            ${filings.map((f, i) => {
                const filingKey = f.primary_document.data_url;
                const isOpen = expandedFilings.has(filingKey);
                const txns = f.primary_document.non_derivative_transactions.filter(t => t.transaction_code === 'P' || t.transaction_code === 'S');
                const txnSummary = txns.map(t => {
                    const action = t.transaction_aquired_disposed_code === 'A' ? 'Buy' : 'Sell';
                    return `${action} ${Number(t.transaction_shares).toLocaleString()} @ $${Number(t.transaction_price_per_share).toFixed(2)}`;
                }).join('<br>');
                return `
                <tr class="filing-row${isOpen ? ' expanded' : ''}" data-key="${filingKey}">
                    <td class="expand-toggle">${isOpen ? '&#9660;' : '&#9654;'}</td>
                    <td>${f.company.company_conformed_name}</td>
                    <td>${f.primary_document.trading_symbol}</td>
                    <td>${f.owner.company_conformed_name}</td>
                    <td>${f.primary_document.owner_relationship}</td>
                    <td>${txnSummary || '-'}</td>
                    <td>${new Date(f.accepted_date).toLocaleString('en-US', { timeZone: 'America/New_York' })}</td>
                </tr>
                <tr class="filing-detail${isOpen ? ' open' : ''}" data-key="${filingKey}">
                    <td colspan="7">
                        <div class="detail-content">${renderFilingDetail(f)}</div>
                    </td>
                </tr>`;
            }).join('')}
        </tbody>
    `;

    table.querySelectorAll('.filing-row').forEach(row => {
        row.addEventListener('click', () => {
            const key = row.dataset.key;
            const detail = table.querySelector(`.filing-detail[data-key="${key}"]`);
            const toggle = row.querySelector('.expand-toggle');
            const isOpen = detail.classList.toggle('open');
            row.classList.toggle('expanded', isOpen);
            toggle.innerHTML = isOpen ? '&#9660;' : '&#9654;';
            if (isOpen) {
                expandedFilings.add(key);
            } else {
                expandedFilings.delete(key);
            }
        });
    });

    // Restore score detail content for panels that were open before refresh
    table.querySelectorAll('.score-btn').forEach(async btn => {
        if (scoredFilings.has(btn.dataset.filingKey)) {
            const key = btn.dataset.filingKey;
            const container = btn.nextElementSibling;
            container.innerHTML = '<p>Loading scores...</p>';
            try {
                const res = await fetch(`${API_URL}/filings/score?data_url=${encodeURIComponent(key)}`);
                const scores = await res.json();
                renderScoreContent(container, scores);
            } catch (err) {
                container.innerHTML = `<p class="error">Failed to load scores: ${err.message}</p>`;
            }
        }
    });

    filingsContainer.appendChild(table);
}

function renderFilteredFilings() {
    const query = tickerFilter.value.trim().toUpperCase();
    const filtered = query
        ? allFilings.filter(f => f.primary_document.trading_symbol.toUpperCase().includes(query))
        : allFilings;
    filingsContainer.innerHTML = '';
    renderFilings(filtered);
}

async function loadStoredFilings() {
    try {
        const response = await fetch(`${API_URL}/filings`);
        allFilings = await response.json();
        renderFilteredFilings();
    } catch (err) {
        filingsContainer.innerHTML = `<p class="error">Failed to load filings: ${err.message}</p>`;
    }
}

function startFilingsRefresh() {
    if (!filingsRefreshInterval) {
        filingsRefreshInterval = setInterval(loadStoredFilings, 30000);
    }
}

function stopFilingsRefresh() {
    if (filingsRefreshInterval) {
        clearInterval(filingsRefreshInterval);
        filingsRefreshInterval = null;
    }
}

scraperToggleBtn.addEventListener('click', toggleScraper);

// Transaction code checkboxes
const txnCodeContainer = document.getElementById('transaction-code-checkboxes');

async function loadTransactionCodes() {
    try {
        const res = await fetch(`${API_URL}/controls/transaction-codes`);
        const data = await res.json();
        const codes = data.codes;
        const allowed = new Set(data.allowed);

        txnCodeContainer.innerHTML = '';
        const sorted = Object.entries(codes).sort(([a], [b]) => {
            const priority = ['P', 'S'];
            const ai = priority.indexOf(a), bi = priority.indexOf(b);
            if (ai !== -1 && bi !== -1) return ai - bi;
            if (ai !== -1) return -1;
            if (bi !== -1) return 1;
            return a.localeCompare(b);
        });
        for (const [code, description] of sorted) {
            const label = document.createElement('label');
            label.className = 'checkbox-label';
            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.value = code;
            checkbox.checked = allowed.has(code);
            checkbox.addEventListener('change', saveTransactionCodes);
            label.appendChild(checkbox);
            label.appendChild(document.createTextNode(` ${code} — ${description}`));
            txnCodeContainer.appendChild(label);
        }
    } catch {
        txnCodeContainer.innerHTML = '<p class="error">Failed to load transaction codes</p>';
    }
}

async function saveTransactionCodes() {
    const checked = [...txnCodeContainer.querySelectorAll('input:checked')].map(cb => cb.value);
    try {
        await fetch(`${API_URL}/controls/transaction-codes`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ allowed: checked }),
        });
    } catch {
        // silently fail, checkbox state is still visible
    }
}

// Direct ownership filter toggle
const filterDirectOwnership = document.getElementById('filter-direct-ownership');

async function loadFilterDirectOwnership() {
    try {
        const res = await fetch(`${API_URL}/controls/filter-direct-ownership`);
        const data = await res.json();
        filterDirectOwnership.checked = data.enabled;
    } catch {}
}

filterDirectOwnership.addEventListener('change', async () => {
    try {
        await fetch(`${API_URL}/controls/filter-direct-ownership`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: filterDirectOwnership.checked }),
        });
    } catch {}
});

// 10b5-1 filter toggle
const filter10b51 = document.getElementById('filter-10b5-1');

async function loadFilter10b51() {
    try {
        const res = await fetch(`${API_URL}/controls/filter-10b5-1`);
        const data = await res.json();
        filter10b51.checked = data.enabled;
    } catch {}
}

filter10b51.addEventListener('change', async () => {
    try {
        await fetch(`${API_URL}/controls/filter-10b5-1`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: filter10b51.checked }),
        });
    } catch {}
});

// Minimum transaction value slider
const minTxnSlider = document.getElementById('min-txn-value');
const minTxnDisplay = document.getElementById('min-txn-value-display');

function formatDollar(val) {
    return '$' + Number(val).toLocaleString();
}

async function loadMinTxnValue() {
    try {
        const res = await fetch(`${API_URL}/controls/min-transaction-value`);
        const data = await res.json();
        minTxnSlider.value = data.value;
        minTxnDisplay.textContent = formatDollar(data.value);
    } catch {}
}

minTxnSlider.addEventListener('input', () => {
    minTxnDisplay.textContent = formatDollar(minTxnSlider.value);
});

minTxnSlider.addEventListener('change', async () => {
    try {
        await fetch(`${API_URL}/controls/min-transaction-value`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ value: Number(minTxnSlider.value) }),
        });
    } catch {}
});

// Ownership score sliders
const ownershipContainer = document.getElementById('ownership-score-sliders');
let ownershipTitles = {};

async function loadOwnershipScores() {
    try {
        const res = await fetch(`${API_URL}/controls/ownership-scores`);
        const data = await res.json();
        ownershipTitles = data.titles;
        const scores = data.scores;

        ownershipContainer.innerHTML = '';
        const defaults = data.defaults;
        const sorted = Object.entries(ownershipTitles).sort(([a], [b]) => (defaults[b] ?? 0) - (defaults[a] ?? 0));
        for (const [key, label] of sorted) {
            const value = scores[key] ?? 0;
            const row = document.createElement('div');
            row.className = 'slider-row';
            row.innerHTML = `
                <label class="ownership-label">${label}</label>
                <input type="range" class="ownership-slider" data-key="${key}" min="0" max="1" step="0.05" value="${value}">
                <span class="ownership-value">${value.toFixed(2)}</span>
            `;
            const slider = row.querySelector('input');
            const display = row.querySelector('.ownership-value');
            slider.addEventListener('input', () => {
                display.textContent = Number(slider.value).toFixed(2);
            });
            slider.addEventListener('change', saveOwnershipScores);
            ownershipContainer.appendChild(row);
        }
    } catch {
        ownershipContainer.innerHTML = '<p class="error">Failed to load ownership scores</p>';
    }
}

async function saveOwnershipScores() {
    const scores = {};
    for (const slider of ownershipContainer.querySelectorAll('.ownership-slider')) {
        scores[slider.dataset.key] = Number(slider.value);
    }
    try {
        await fetch(`${API_URL}/controls/ownership-scores`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ scores }),
        });
    } catch {}
}

// Scoring window slider
const scoringWindowSlider = document.getElementById('scoring-window');
const scoringWindowDisplay = document.getElementById('scoring-window-display');

async function loadScoringWindow() {
    try {
        const res = await fetch(`${API_URL}/controls/scoring-window`);
        const data = await res.json();
        scoringWindowSlider.value = data.value;
        scoringWindowDisplay.textContent = `${data.value} days`;
    } catch {}
}

scoringWindowSlider.addEventListener('input', () => {
    scoringWindowDisplay.textContent = `${scoringWindowSlider.value} days`;
});

scoringWindowSlider.addEventListener('change', async () => {
    try {
        await fetch(`${API_URL}/controls/scoring-window`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ value: Number(scoringWindowSlider.value) }),
        });
    } catch {}
});

// Cluster cap slider
const clusterCapSlider = document.getElementById('cluster-cap');
const clusterCapDisplay = document.getElementById('cluster-cap-display');

async function loadClusterCap() {
    try {
        const res = await fetch(`${API_URL}/controls/cluster-cap`);
        const data = await res.json();
        clusterCapSlider.value = data.value;
        clusterCapDisplay.textContent = data.value;
    } catch {}
}

clusterCapSlider.addEventListener('input', () => {
    clusterCapDisplay.textContent = clusterCapSlider.value;
});

clusterCapSlider.addEventListener('change', async () => {
    try {
        await fetch(`${API_URL}/controls/cluster-cap`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ value: Number(clusterCapSlider.value) }),
        });
    } catch {}
});

checkHealth();
loadTransactionCodes();
loadFilterDirectOwnership();
loadFilter10b51();
loadMinTxnValue();
loadOwnershipScores();
loadScoringWindow();
loadClusterCap();
checkScraperStatus().then(() => {
    if (scraperActive) {
        statusPollInterval = setInterval(checkScraperStatus, 5000);
    }
});
