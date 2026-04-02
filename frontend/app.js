const API_URL = 'http://localhost:5000';

const statusEl = document.getElementById('status');
const fetchBtn = document.getElementById('fetch-filings-btn');
const filingsContainer = document.getElementById('filings-container');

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

async function fetchRecentFilings() {
    fetchBtn.disabled = true;
    fetchBtn.textContent = 'Fetching...';
    filingsContainer.innerHTML = '';

    try {
        const response = await fetch(`${API_URL}/filings/recent`);
        const filings = await response.json();
        renderFilings(filings);
    } catch (err) {
        filingsContainer.innerHTML = `<p class="error">Failed to fetch filings: ${err.message}</p>`;
    } finally {
        fetchBtn.disabled = false;
        fetchBtn.textContent = 'Fetch Recent Filings';
    }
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
                <th>Form Type</th>
                <th>Accepted Date</th>
                <th>Data URL</th>
            </tr>
        </thead>
        <tbody>
            ${filings.map(f => `
                <tr>
                    <td>${f.form_type}</td>
                    <td>${f.accepted_date}</td>
                    <td><a href="${f.data_url}" target="_blank">View</a></td>
                </tr>
            `).join('')}
        </tbody>
    `;
    filingsContainer.appendChild(table);
}

fetchBtn.addEventListener('click', fetchRecentFilings);
checkHealth();
