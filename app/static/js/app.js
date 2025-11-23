// ============================================
// COGNITIVE PROSE ENGINE - CLIENT-SIDE JS
// ============================================

// Quota modal
document.addEventListener('DOMContentLoaded', () => {
    const modal = document.getElementById('quotaModal');
    const btn = document.getElementById('quotaBtn');
    const span = document.getElementsByClassName('close')[0];

    if (btn) {
        btn.onclick = async () => {
            modal.style.display = 'block';
            await loadQuotaStats();
        };
    }

    if (span) {
        span.onclick = () => {
            modal.style.display = 'none';
        };
    }

    window.onclick = (event) => {
        if (event.target == modal) {
            modal.style.display = 'none';
        }
    };
});

async function loadQuotaStats() {
    try {
        const response = await fetch('/api/quota');
        const data = await response.json();
        
        const statsDiv = document.getElementById('quotaStats');
        statsDiv.innerHTML = `
            <div class="quota-card">
                <h3>🚀 Groq (Llama 3.3 70B)</h3>
                <div class="quota-bar">
                    <div class="quota-fill" style="width: ${data.groq.percentage}%"></div>
                </div>
                <p>${data.groq.requests_used} / ${data.groq.requests_limit} requests</p>
                <p>Usage: ${data.groq.percentage.toFixed(1)}%</p>
            </div>
            
            <div class="quota-card">
                <h3>🧠 Gemini (Flash 2.0)</h3>
                <div class="quota-bar">
                    <div class="quota-fill" style="width: ${data.gemini.percentage}%"></div>
                </div>
                <p>${data.gemini.requests_used} / ${data.gemini.requests_limit} requests</p>
                <p>Usage: ${data.gemini.percentage.toFixed(1)}%</p>
            </div>
        `;
    } catch (error) {
        console.error('Failed to load quota stats:', error);
    }
}

// Auto-refresh quota on home page
if (window.location.pathname === '/') {
    setInterval(loadQuotaStats, 30000); // Refresh every 30 seconds
}
