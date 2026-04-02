const API_URL = 'http://localhost:5000';

const statusEl = document.getElementById('status');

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

checkHealth();
