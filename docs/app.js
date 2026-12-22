// Opened locally (as a file or from localhost), use the local backend; anywhere else, such as
// GitHub Pages, use the deployed API. Override by defining window.MARKETWATCH_API_URL before app.js loads.
const PRODUCTION_API_URL = 'https://mwbackend.adamvinch.com';
const LOCAL_HOSTNAMES = ['', 'localhost', '127.0.0.1'];
const API_URL = window.MARKETWATCH_API_URL
    || (LOCAL_HOSTNAMES.includes(location.hostname) ? 'http://localhost:5000' : PRODUCTION_API_URL);

const SUPABASE_URL = 'https://tbokghiaojsiowuvhius.supabase.co';
const SUPABASE_ANON_KEY = 'sb_publishable_G67f7Q8eIbR8WlzDIf7Dag_pPk5nx9o';

// Supabase email links (invite, password reset) land here with the result in the URL hash. Read it
// before creating the client, which consumes and clears the hash.
const authLinkParams = new URLSearchParams(location.hash.slice(1));

const supabaseClient = window.supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY);

let accessToken = null;

async function apiFetch(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);
    const res = await fetch(`${API_URL}${path}`, { ...options, headers });
    if (res.status === 401) {
        await supabaseClient.auth.signOut();
        showLogin();
        throw new Error('unauthorized');
    }
    return res;
}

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
        const response = await apiFetch('/health');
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
        const res = await apiFetch('/filings/status');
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
        await apiFetch(endpoint, { method: 'POST' });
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
        const res = await apiFetch(`/filings/score?data_url=${encodeURIComponent(key)}`);
        const scores = await res.json();
        renderScoreContent(container, scores);
    } catch (err) {
        container.innerHTML = `<p class="error">Failed to load scores: ${err.message}</p>`;
    }
}

const METRIC_INFO = {
    dip: {
        title: 'Dip Score',
        body: `
            <p>Measures how depressed the stock price was at the time of an insider buy. A higher score means the insider bought into greater weakness.</p>
            <h5>Calculation</h5>
            <ul>
                <li>Pull the 30 trading-day closing prices ending the day before the earliest transaction in the filing.</li>
                <li><code>pct_drop = max((30d_high − filing_price) / 30d_high, 0)</code></li>
                <li><code>dip_score = 1 − exp(−DIP_STEEPNESS × pct_drop)</code> &mdash; a saturating curve in the range [0, 1].</li>
            </ul>
            <h5>How it scores</h5>
            <p>Only computed when the dominant direction is Buy. Acts as price context: a CEO buying at all-time highs is a weaker signal than one buying after a 15% pullback.</p>`,
    },
    rsi: {
        title: 'RSI (14-day)',
        body: `
            <p>Wilder's Relative Strength Index over the 14 trading days leading up to the earliest transaction date. Indicates whether the stock was overbought or oversold at the time of trade.</p>
            <h5>Calculation</h5>
            <ul>
                <li>Compute daily price deltas; split into gains (positive) and losses (absolute negative).</li>
                <li>Seed: <code>avg_gain</code> and <code>avg_loss</code> = simple mean of the first 14 values.</li>
                <li>Wilder smoothing for each subsequent day: <code>avg = (prev × 13 + current) / 14</code>.</li>
                <li><code>RS = avg_gain / avg_loss</code>, <code>RSI = 100 − 100 / (1 + RS)</code>.</li>
            </ul>
            <h5>How it scores</h5>
            <p>Currently shown as context only &mdash; not folded into the composite score. Below 30 is oversold (bullish backdrop for buys); above 70 is overbought (bearish backdrop for sells). Contrarian insider trades against momentum are more informative.</p>`,
    },
    seasonality: {
        title: 'Sector Seasonality',
        body: `
            <p>Historical calendar-month bias for the filing's sector, drawn from the patterns catalogued in the Stock Trader's Almanac (Hirsch).</p>
            <h5>How it's derived</h5>
            <ul>
                <li>The company's SIC code (from the filing header) is mapped to one of ~14 sector buckets.</li>
                <li>Each sector has a 12-month bias vector on a <code>-2..+2</code> scale: <strong>+2</strong> strong tailwind, <strong>+1</strong> mild tailwind, <strong>0</strong> neutral, <strong>-1</strong> mild headwind, <strong>-2</strong> strong headwind.</li>
                <li>The month is taken from the earliest P/S transaction in the filing (falling back to the filing's accepted date).</li>
                <li><strong>Alignment</strong> compares the seasonal bias to the trade direction. A buy in a tailwind month is <em>with</em> seasonality; a buy in a headwind month is <em>against</em>. Trades moving <em>against</em> seasonality are arguably the more interesting signal — the insider is acting on something stronger than the calendar.</li>
            </ul>
            <h5>How it scores</h5>
            <p>Context only &mdash; <strong>not folded into the composite score</strong>. Broad-market seasonality is too coarse to move a per-filing signal grounded in observable insider behavior, but it adds useful background colour to the trade.</p>`,
    },
    macd: {
        title: 'MACD (12, 26, 9)',
        body: `
            <p>Trend / momentum indicator built from exponential moving averages of closing prices.</p>
            <h5>Calculation</h5>
            <ul>
                <li><code>MACD line = EMA(close, 12) − EMA(close, 26)</code></li>
                <li><code>Signal line = EMA(MACD line, 9)</code></li>
                <li><code>Histogram = MACD line − Signal line</code></li>
                <li>EMAs are seeded with an SMA of the first <em>period</em> values, then smoothed with multiplier <code>2 / (period + 1)</code>.</li>
            </ul>
            <h5>Signal labels</h5>
            <ul>
                <li><strong>Bullish / Bearish Crossover</strong> &mdash; histogram changed sign vs. the prior day.</li>
                <li><strong>Bullish</strong> / <strong>Bearish</strong> &mdash; histogram and MACD line both above (below) zero.</li>
                <li><strong>Bullish (recovering)</strong> &mdash; histogram positive but MACD still below zero.</li>
                <li><strong>Bearish (weakening)</strong> &mdash; histogram negative but MACD still above zero.</li>
                <li><strong>Momentum</strong> &mdash; <em>accelerating</em> if |histogram| grew vs. the prior day, else <em>fading</em>.</li>
            </ul>
            <h5>How it scores</h5>
            <p>Displayed as context only &mdash; not folded into the composite score. Useful for confirming whether an insider is trading with or against the prevailing trend.</p>`,
    },
    conviction: {
        title: 'Conviction Score',
        body: `
            <p>Captures how much skin the individual insider is putting in the game. A $12M buy that grows the position 10% is a much stronger signal than a $14k trim.</p>
            <h5>Calculation</h5>
            <ul>
                <li><strong>Direction</strong> = whichever of Buy (P) / Sell (S) has the larger dollar volume in the filing.</li>
                <li><strong>Dollar volume</strong> &amp; <strong>VWAP</strong> are computed across the dominant-direction transactions only: <code>VWAP = dollar_volume / shares_in_direction</code>.</li>
                <li><strong>Shares before</strong> = final <code>shares_owned_following_transaction</code> minus net (buys − sells) across all P/S transactions in the filing.</li>
                <li><strong>Prior position value</strong> = <code>shares_before × VWAP</code>.</li>
                <li><strong>Ratio</strong> = <code>dollar_volume / prior_position_value</code> &mdash; what fraction of their existing stake this trade represents.</li>
                <li><strong>Effective ratio</strong> = <code>ratio × (1 + ownership_score)</code> &mdash; senior roles (CEO, CFO) get an additional weight.</li>
                <li><strong>Score</strong> = <code>(1 − exp(−CONVICTION_DECAY × effective_ratio)) × volume_dampener</code>, where <code>volume_dampener = min(dollar_volume / CONVICTION_VOLUME_BASELINE, 1)</code>.</li>
                <li>If there's no prior position, score is 1.0 when dollar volume clears the minimum transaction value, else 0.</li>
            </ul>
            <h5>How it scores</h5>
            <p>0&ndash;1. The volume dampener prevents very small trades from earning a high score even when they form a large fraction of an essentially-empty prior position. The exponential decay saturates so a trade doubling the position scores nearly as high as one tripling it.</p>`,
    },
    cluster: {
        title: 'Cluster Score',
        body: `
            <p>Captures the collective insider signal: how many insiders are aligned, how senior they are, and how tightly clustered the trades are in time.</p>
            <h5>Calculation</h5>
            <p>Looks at this filing plus all peer filings on the same ticker within the configured <em>scoring window</em>. Each unique insider (by CIK) is counted once, with their dominant direction.</p>
            <ul>
                <li><strong>Aligned</strong> = insiders trading in the same direction as this filing; <strong>Opposed</strong> = the rest.</li>
                <li><strong>Breadth</strong> = <code>clamp((aligned − opposed) / CLUSTER_CAP, 0, 1)</code>. Saturates once enough insiders agree.</li>
                <li><strong>Weighted sum</strong> = volume-weighted ownership scores: each insider contributes <code>±ownership_score × (their_volume / total_volume)</code>, sign +1 if aligned, −1 if opposed.</li>
                <li><strong>Quality</strong> = <code>max(weighted_sum / max_ownership_score, 0)</code>. Normalized so a CEO acting alone reaches 1.0.</li>
                <li><strong>Velocity</strong> = exponential time-decay over the scoring window: <code>Σ exp(−decay × days_ago) / N</code> for aligned insiders, with <code>decay = 3 / SCORING_WINDOW</code>. 1.0 when every aligned trade is today, near 0 when spread across the full window. Returns 1.0 (neutral) for a single insider.</li>
                <li><strong>Score</strong> = <code>min(breadth × quality × velocity, 1.0)</code>.</li>
            </ul>
            <h5>How it scores</h5>
            <p>0&ndash;1. Multiplicative, so a weak factor (e.g. only one CEO &mdash; breadth 0.33) drags the whole score down. Tunable via the cluster cap, ownership weights, and scoring window on the Controls page.</p>`,
    },
};

function infoIcon(metric) {
    return `<button class="info-icon" data-metric="${metric}" title="How this is calculated" aria-label="How this is calculated">i</button>`;
}

function renderMacdChart(series) {
    if (!series || series.length < 2) return '';

    const w = 300, h = 120, padL = 6, padR = 6, padT = 14, padB = 6;
    const innerW = w - padL - padR;
    const innerH = h - padT - padB;
    const n = series.length;

    const vals = series.flatMap(p => [p.macd, p.signal, p.histogram]);
    vals.push(0);
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    const range = (maxV - minV) || 1;

    const xAt = i => padL + (i / (n - 1)) * innerW;
    const yAt = v => padT + ((maxV - v) / range) * innerH;
    const zeroY = yAt(0);

    const barW = Math.max(1, innerW / n - 1);
    const bars = series.map((p, i) => {
        const top = yAt(Math.max(p.histogram, 0));
        const height = Math.max(Math.abs(yAt(p.histogram) - zeroY), 0.5);
        const fill = p.histogram >= 0 ? '#4caf50' : '#f44336';
        return `<rect x="${(xAt(i) - barW / 2).toFixed(2)}" y="${top.toFixed(2)}" width="${barW.toFixed(2)}" height="${height.toFixed(2)}" fill="${fill}" opacity="0.55"/>`;
    }).join('');

    const buildPath = key => series
        .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xAt(i).toFixed(2)} ${yAt(p[key]).toFixed(2)}`)
        .join(' ');

    return `
        <svg class="macd-chart" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" preserveAspectRatio="none" role="img" aria-label="MACD trend chart">
            <line x1="${padL}" y1="${zeroY.toFixed(2)}" x2="${w - padR}" y2="${zeroY.toFixed(2)}" stroke="#444" stroke-width="0.5" stroke-dasharray="2,2"/>
            ${bars}
            <path d="${buildPath('macd')}" fill="none" stroke="#5b9bd5" stroke-width="1.4"/>
            <path d="${buildPath('signal')}" fill="none" stroke="#e8a04c" stroke-width="1.4"/>
            <g font-size="9">
                <rect x="${padL}" y="2" width="6" height="6" fill="#5b9bd5"/>
                <text x="${padL + 9}" y="8" fill="#aaa">MACD</text>
                <rect x="${padL + 44}" y="2" width="6" height="6" fill="#e8a04c"/>
                <text x="${padL + 53}" y="8" fill="#aaa">Signal</text>
                <rect x="${padL + 88}" y="2" width="6" height="6" fill="#888" opacity="0.55"/>
                <text x="${padL + 97}" y="8" fill="#aaa">Histogram</text>
            </g>
        </svg>
    `;
}

const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'];

function renderSeasonality(s) {
    const monthName = MONTH_NAMES[(s.month - 1) % 12] || '';
    const biasClass = s.bias_value > 0 ? 'bias-tailwind'
        : s.bias_value < 0 ? 'bias-headwind'
        : 'bias-neutral';
    const alignmentLabel = s.alignment === 'with' ? 'Trading with seasonality'
        : s.alignment === 'against' ? 'Trading against seasonality'
        : '—';
    return `
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value ${biasClass}">${s.bias_label}</span>
                <span class="score-label">Sector Seasonality ${infoIcon('seasonality')}</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">Sector:</span> ${s.sector_label}</div>
                <div><span class="detail-label">Month:</span> ${monthName}</div>
                <div><span class="detail-label">Bias:</span> ${s.bias_value > 0 ? '+' : ''}${s.bias_value} (${s.strength})</div>
                <div><span class="detail-label">Alignment:</span> ${alignmentLabel}</div>
                <div class="seasonality-note">${s.note}</div>
            </div>
        </div>`;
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
                <span class="score-label">Dip Score ${infoIcon('dip')}</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">Drop from 30-day high at time of purchase</span></div>
            </div>
        </div>` : ''}
        ${scores.rsi != null ? `
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${scores.rsi.toFixed(2)}</span>
                <span class="score-label">RSI (14-day) ${infoIcon('rsi')}</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">${scores.rsi < 30 ? 'Oversold' : scores.rsi > 70 ? 'Overbought' : 'Neutral'}</span></div>
            </div>
        </div>` : ''}
        ${scores.seasonality != null ? renderSeasonality(scores.seasonality) : ''}
        ${scores.macd != null ? `
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${scores.macd.signal}</span>
                <span class="score-label">MACD (12, 26, 9) ${infoIcon('macd')}</span>
            </div>
            <div class="score-components">
                <div><span class="detail-label">MACD Line:</span> ${scores.macd.macd_line.toFixed(4)}</div>
                <div><span class="detail-label">Signal Line:</span> ${scores.macd.signal_line.toFixed(4)}</div>
                <div><span class="detail-label">Histogram:</span> ${scores.macd.histogram.toFixed(4)}</div>
                <div><span class="detail-label">Momentum:</span> ${scores.macd.momentum}</div>
            </div>
            <div class="score-chart">${renderMacdChart(scores.macd.series)}</div>
        </div>` : ''}
        <div class="score-summary">
            <div class="score-main">
                <span class="score-value">${cv.score.toFixed(3)}</span>
                <span class="score-label">Conviction Score ${infoIcon('conviction')}</span>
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
                <span class="score-label">Cluster Score ${infoIcon('cluster')}</span>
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

function openMetricInfo(metric) {
    const info = METRIC_INFO[metric];
    if (!info) return;
    const overlay = document.getElementById('metric-info-overlay');
    const titleEl = document.getElementById('metric-info-title');
    const bodyEl = document.getElementById('metric-info-body');
    titleEl.textContent = info.title;
    bodyEl.innerHTML = info.body;
    overlay.classList.add('open');
}

function closeMetricInfo() {
    document.getElementById('metric-info-overlay').classList.remove('open');
}

document.addEventListener('click', (e) => {
    const icon = e.target.closest('.info-icon');
    if (icon) {
        e.stopPropagation();
        openMetricInfo(icon.dataset.metric);
        return;
    }
    const overlay = document.getElementById('metric-info-overlay');
    if (overlay && overlay.classList.contains('open')) {
        if (e.target === overlay || e.target.closest('.metric-info-close')) {
            closeMetricInfo();
        }
    }
});

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeMetricInfo();
});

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
                const res = await apiFetch(`/filings/score?data_url=${encodeURIComponent(key)}`);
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
        const response = await apiFetch('/filings');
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
        const res = await apiFetch('/controls/transaction-codes');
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
        await apiFetch('/controls/transaction-codes', {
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
        const res = await apiFetch('/controls/filter-direct-ownership');
        const data = await res.json();
        filterDirectOwnership.checked = data.enabled;
    } catch {}
}

filterDirectOwnership.addEventListener('change', async () => {
    try {
        await apiFetch('/controls/filter-direct-ownership', {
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
        const res = await apiFetch('/controls/filter-10b5-1');
        const data = await res.json();
        filter10b51.checked = data.enabled;
    } catch {}
}

filter10b51.addEventListener('change', async () => {
    try {
        await apiFetch('/controls/filter-10b5-1', {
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
        const res = await apiFetch('/controls/min-transaction-value');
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
        await apiFetch('/controls/min-transaction-value', {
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
        const res = await apiFetch('/controls/ownership-scores');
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
        await apiFetch('/controls/ownership-scores', {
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
        const res = await apiFetch('/controls/scoring-window');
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
        await apiFetch('/controls/scoring-window', {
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
        const res = await apiFetch('/controls/cluster-cap');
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
        await apiFetch('/controls/cluster-cap', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ value: Number(clusterCapSlider.value) }),
        });
    } catch {}
});

const loginScreen = document.getElementById('login-screen');
const appRoot = document.getElementById('app-root');
const loginForm = document.getElementById('login-form');
const loginEmail = document.getElementById('login-email');
const loginPassword = document.getElementById('login-password');
const loginSubmit = document.getElementById('login-submit');
const loginErrorEl = document.getElementById('login-error');
const logoutBtn = document.getElementById('logout-btn');
const setPasswordScreen = document.getElementById('set-password-screen');
const setPasswordForm = document.getElementById('set-password-form');
const setPasswordEmail = document.getElementById('set-password-email');
const newPassword = document.getElementById('new-password');
const confirmPassword = document.getElementById('confirm-password');
const setPasswordSubmit = document.getElementById('set-password-submit');
const setPasswordErrorEl = document.getElementById('set-password-error');

// Id of the user who still has to choose a password, so reloading the page doesn't skip the form.
const PASSWORD_PENDING_KEY = 'marketwatch-password-pending';

function showLogin() {
    accessToken = null;
    localStorage.removeItem(PASSWORD_PENDING_KEY);
    appRoot.classList.add('hidden');
    setPasswordScreen.classList.add('hidden');
    loginScreen.classList.remove('hidden');
    if (statusPollInterval) {
        clearInterval(statusPollInterval);
        statusPollInterval = null;
    }
    stopFilingsRefresh();
    loginPassword.value = '';
    loginEmail.focus();
}

function showSetPassword(user) {
    localStorage.setItem(PASSWORD_PENDING_KEY, user.id);
    appRoot.classList.add('hidden');
    loginScreen.classList.add('hidden');
    setPasswordScreen.classList.remove('hidden');
    setPasswordEmail.value = user.email;
    newPassword.focus();
}

function showApp() {
    loginScreen.classList.add('hidden');
    setPasswordScreen.classList.add('hidden');
    appRoot.classList.remove('hidden');
    loadInitialState();
}

function loadInitialState() {
    checkHealth();
    loadTransactionCodes();
    loadFilterDirectOwnership();
    loadFilter10b51();
    loadMinTxnValue();
    loadOwnershipScores();
    loadScoringWindow();
    loadClusterCap();
    checkScraperStatus().then(() => {
        if (scraperActive && !statusPollInterval) {
            statusPollInterval = setInterval(checkScraperStatus, 5000);
        }
    });
}

loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    loginErrorEl.textContent = '';
    loginSubmit.disabled = true;
    try {
        const { data, error } = await supabaseClient.auth.signInWithPassword({
            email: loginEmail.value,
            password: loginPassword.value,
        });
        if (error) {
            loginErrorEl.textContent = error.message;
            return;
        }
        accessToken = data.session.access_token;
        showApp();
    } finally {
        loginSubmit.disabled = false;
    }
});

setPasswordForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    setPasswordErrorEl.textContent = '';
    if (newPassword.value !== confirmPassword.value) {
        setPasswordErrorEl.textContent = 'Passwords do not match.';
        return;
    }
    setPasswordSubmit.disabled = true;
    try {
        const { error } = await supabaseClient.auth.updateUser({ password: newPassword.value });
        if (error) {
            setPasswordErrorEl.textContent = error.message;
            return;
        }
        localStorage.removeItem(PASSWORD_PENDING_KEY);
        setPasswordForm.reset();
        showApp();
    } finally {
        setPasswordSubmit.disabled = false;
    }
});

logoutBtn.addEventListener('click', async () => {
    await supabaseClient.auth.signOut();
    showLogin();
});

supabaseClient.auth.onAuthStateChange((event, session) => {
    if (session) {
        accessToken = session.access_token;
    } else {
        accessToken = null;
    }
});

function authLinkErrorMessage() {
    if (authLinkParams.get('error_code') === 'otp_expired') {
        return 'This link has expired or was already used. Ask for a new one.';
    }
    return authLinkParams.get('error_description') || 'This link did not work. Ask for a new one.';
}

(async function init() {
    const isPasswordLink = ['invite', 'recovery'].includes(authLinkParams.get('type'));
    const isFailedLink = authLinkParams.has('error') || authLinkParams.has('error_code');

    const { data } = await supabaseClient.auth.getSession();
    const session = data.session;
    if (isFailedLink) history.replaceState(null, '', location.pathname + location.search);

    // If the link was rejected, an earlier session (maybe another user's) can still be active. Only
    // offer to set a password when the session is the one the link created.
    const linkSignedIn = Boolean(session) && isPasswordLink
        && session.access_token === authLinkParams.get('access_token');

    if (session) {
        accessToken = session.access_token;
        if (linkSignedIn || localStorage.getItem(PASSWORD_PENDING_KEY) === session.user.id) {
            showSetPassword(session.user);
        } else {
            showApp();
        }
    } else {
        showLogin();
        if (isFailedLink || isPasswordLink) loginErrorEl.textContent = authLinkErrorMessage();
    }
})();
