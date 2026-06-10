document.addEventListener('DOMContentLoaded', () => {

    /* ===============================
       INIT PREDICT PAGE
       =============================== */
    if (document.getElementById('drop-img')) {
        setupUpload('drop-img', 'input-img', 'image');
        setupUpload('drop-audio', 'input-audio', 'audio');
    }

    /* ===============================
       INIT CONTACT PAGE
       =============================== */
    const contactForm = document.getElementById('contactForm');
    if (contactForm) {
        contactForm.addEventListener('submit', sendMessage);
    }
});

/* =========================================
   1. UPLOAD & PREDICTION LOGIC
   ========================================= */

function setupUpload(dropId, inputId, type) {
    const drop = document.getElementById(dropId);
    const input = document.getElementById(inputId);

    if (!drop || !input) return;

    drop.addEventListener('click', () => input.click());

    input.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleUpload(e.target.files[0], type);
        }
    });

    drop.addEventListener('dragover', (e) => {
        e.preventDefault();
        drop.style.borderColor = 'var(--primary-brand)';
        drop.style.backgroundColor = '#EEF2FF';
    });

    drop.addEventListener('dragleave', (e) => {
        e.preventDefault();
        drop.style.borderColor = '#D1D5DB';
        drop.style.backgroundColor = '#F9FAFB';
    });

    drop.addEventListener('drop', (e) => {
        e.preventDefault();
        drop.style.borderColor = '#D1D5DB';
        drop.style.backgroundColor = '#F9FAFB';

        if (e.dataTransfer.files.length > 0) {
            handleUpload(e.dataTransfer.files[0], type);
        }
    });
}

function switchTab(type) {
    const isImage = type === 'image';

    document.getElementById('btn-tab-image')?.classList.toggle('active', isImage);
    document.getElementById('btn-tab-audio')?.classList.toggle('active', !isImage);

    document.getElementById('image-section')?.classList.toggle('hidden', !isImage);
    document.getElementById('audio-section')?.classList.toggle('hidden', isImage);
}

async function handleUpload(file, type) {
    if (!file) return;

    switchTab(type);

    const loader = document.getElementById('loading-overlay');
    if (loader) loader.style.display = 'flex';

    /* ---------- PREVIEW ---------- */
    if (type === 'image') {
        const img = document.getElementById('preview-img');
        if (img) img.src = URL.createObjectURL(file);

        document.getElementById('preview-container')?.classList.remove('hidden');
        document.getElementById('img-result')?.classList.add('hidden');

    } else {
        const audio = document.getElementById('audio-player');
        if (audio) {
            audio.src = URL.createObjectURL(file);
            audio.load();
            audio.onloadedmetadata = () => {
                const dur = document.getElementById('audio-duration');
                if (dur) dur.innerText = `Duration: ${audio.duration.toFixed(2)} sec`;
            };
        }

        document.getElementById('audio-preview-container')?.classList.remove('hidden');
        document.getElementById('audio-result')?.classList.add('hidden');
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('/analyze', {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const text = await response.text();
            throw new Error(text || "Server error");
        }

        const data = await response.json();

        if (loader) loader.style.display = 'none';

        if (data.error) {
            alert("Error: " + data.error);
            return;
        }

        /* ---------- RESULT UI ---------- */
        if (type === 'image') {
            document.getElementById('img-result')?.classList.remove('hidden');
            document.getElementById('img-emotion').innerText = data.emotion;
            document.getElementById('img-confidence-text').innerText = data.confidence + "%";

            const bar = document.getElementById('img-bar');
            bar.style.width = '0%';
            setTimeout(() => bar.style.width = data.confidence + "%", 100);

        } else {
            document.getElementById('audio-result')?.classList.remove('hidden');
            document.getElementById('audio-emotion').innerText = data.emotion;
            document.getElementById('audio-confidence-text').innerText = data.confidence + "%";

            const bar = document.getElementById('audio-bar');
            bar.style.width = '0%';
            setTimeout(() => bar.style.width = data.confidence + "%", 100);
        }

    } catch (err) {
        if (loader) loader.style.display = 'none';
        console.error("Prediction Error:", err);
        alert("Server error. Please check terminal.");
    }
}

/* =========================================
   2. CONTACT FORM LOGIC
   ========================================= */

async function sendMessage(event) {
    event.preventDefault();

    const name = document.getElementById('contact-name')?.value;
    const email = document.getElementById('contact-email')?.value;
    const message = document.getElementById('contact-message')?.value;
    const btn = document.getElementById('btn-submit');

    if (!name || !email || !message || !btn) return;

    const originalText = btn.innerHTML;
    btn.innerHTML = 'Sending... <i class="fas fa-spinner fa-spin"></i>';
    btn.disabled = true;

    try {
        const response = await fetch('/submit_message', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, email, message })
        });

        const data = await response.json();

        if (data.success) {
            alert("✅ Message sent successfully!");
            document.getElementById('contactForm').reset();
        } else {
            alert("❌ Error: " + data.error);
        }

    } catch (error) {
        console.error("Contact Error:", error);
        alert("❌ Server error. Please try again.");
    }

    btn.innerHTML = originalText;
    btn.disabled = false;
}
