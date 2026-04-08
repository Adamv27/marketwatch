const API_URL = 'http://localhost:5000';

const statusEl = document.getElementById('status');
const scraperToggleBtn = document.getElementById('scraper-toggle-btn');
const scraperStatusEl = document.getElementById('scraper-status');
const filingsContainer = document.getElementById('filings-container');

let scraperActive = false;
let statusPollInterval = null;
let filingsRefreshInterval = null;
let currentPage = 'system';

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

function renderFilings(filings) {
    if (filings.length === 0) {
        filingsContainer.innerHTML = '<p>No filings found.</p>';
        return;
    }

    const count = document.createElement('p');
    count.className = 'filings-count';
    count.textContent = `${filings.length} filings parsed`;
    filingsContainer.appendChild(count);

    const table = document.createElement('table');
    table.innerHTML = `
        <thead>
            <tr>
                <th>Company</th>
                <th>Ticker</th>
                <th>Owner</th>
                <th>Relationship</th>
                <th>Transactions</th>
                <th>Accepted</th>
                <th>Filing</th>
            </tr>
        </thead>
        <tbody>
            ${filings.map(f => {
                const txns = f.primary_document.non_derivative_transactions.filter(t => t.transaction_code === 'P' || t.transaction_code === 'S');
                const txnSummary = txns.map(t => {
                    const action = t.transaction_aquired_disposed_code === 'A' ? 'Buy' : 'Sell';
                    return `${action} ${Number(t.transaction_shares).toLocaleString()} @ $${Number(t.transaction_price_per_share).toFixed(2)}`;
                }).join('<br>');
                return `
                <tr>
                    <td>${f.company.company_conformed_name}</td>
                    <td>${f.primary_document.trading_symbol}</td>
                    <td>${f.owner.company_conformed_name}</td>
                    <td>${f.primary_document.owner_relationship}</td>
                    <td>${txnSummary || '-'}</td>
                    <td>${new Date(f.accepted_date).toLocaleString('en-US', { timeZone: 'America/New_York' })}</td>
                    <td><a href="${f.primary_document.data_url}" target="_blank">View</a></td>
                </tr>`;
            }).join('')}
        </tbody>
    `;
    filingsContainer.appendChild(table);
}

async function loadStoredFilings() {
    try {
        const response = await fetch(`${API_URL}/filings`);
        const filings = await response.json();
        filingsContainer.innerHTML = '';
        renderFilings(filings);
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

checkHealth();
checkScraperStatus().then(() => {
    if (scraperActive) {
        statusPollInterval = setInterval(checkScraperStatus, 5000);
    }
});
