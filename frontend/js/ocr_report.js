/**
 * NeuroBuddyy.AI — Modular Medical Report Image OCR & AI Summary Handler
 * Accepts clear photo/screenshot images (JPG, PNG, WebP), extracts text client-side
 * with Tesseract.js, and routes summaries/suggestions to backend /api/chat & /api/get-suggestions.
 */
(function (global) {
  let _ocrExtractedText = '';

  function esc(str) {
    if (typeof global.sanitizeHTML === 'function') return global.sanitizeHTML(str);
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getApiBase() {
    return (typeof global.BACKEND_URL === 'string') ? global.BACKEND_URL : '';
  }

  async function getHeaders(extra) {
    if (typeof global.nbGetAuthHeaders === 'function') {
      return global.nbGetAuthHeaders(extra || {});
    }
    return extra || {};
  }

  function handleFileUpload(event) {
    const file = event.target.files[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      const msg = 'Please upload a clear photo or screenshot of your report (JPG, PNG, or WebP). Direct PDF files are not supported.';
      if (typeof global.showAppNotification === 'function') global.showAppNotification(msg, 'warning');
      else alert(msg);
      return;
    }

    const reader = new FileReader();
    reader.onload = function (e) {
      const src = e.target.result;
      const modal = document.getElementById('imageAnalysisModal');
      const preview = document.getElementById('imgPreview');
      const preWrap = document.getElementById('imgPreviewWrap');
      const status = document.getElementById('ocrStatus');
      const txtWrap = document.getElementById('ocrTextWrap');
      const anaBtn = document.getElementById('analyseReportBtn');
      const statusTxt = document.getElementById('ocrStatusText');

      preview.src = src;
      preWrap.style.display = 'block';
      status.style.display = 'block';
      txtWrap.style.display = 'none';
      anaBtn.style.display = 'none';
      statusTxt.textContent = 'Extracting text from image…';

      modal.classList.add('show');

      if (typeof global.Tesseract !== 'undefined') {
        global.Tesseract.recognize(src, 'eng', {
          logger: m => {
            if (m.status === 'recognizing text') {
              const pct = Math.round((m.progress || 0) * 100);
              statusTxt.textContent = `Reading image… ${pct}%`;
            }
          }
        }).then(({ data: { text } }) => {
          _ocrExtractedText = text.trim();
          document.getElementById('ocrExtractedText').value = _ocrExtractedText;
          status.style.display = 'none';
          txtWrap.style.display = 'block';
          anaBtn.style.display = 'block';

          if (_ocrExtractedText.length > 10) {
            setTimeout(() => analyseExtractedText(), 400);
          }
        }).catch(err => {
          statusTxt.textContent = '⚠️ Could not read image text. You can type it manually below.';
          txtWrap.style.display = 'block';
          anaBtn.style.display = 'block';
          console.warn('Tesseract error:', err);
        });
      } else {
        statusTxt.textContent = 'OCR library not loaded. Please type relevant text below manually.';
        txtWrap.style.display = 'block';
        anaBtn.style.display = 'block';
      }
    };
    reader.readAsDataURL(file);
    event.target.value = '';
  }

  function closeImageModal() {
    const modal = document.getElementById('imageAnalysisModal');
    if (modal) modal.classList.remove('show');
  }

  function selectReportQuestion(question, btn) {
    if (btn) {
      btn.style.background = '#ede9fe';
      btn.style.fontWeight = '700';
    }
    const input = document.getElementById('userInput');
    if (input) {
      input.value = question;
      input.focus();
      input.dispatchEvent(new Event('input'));
      setTimeout(() => {
        if (typeof global.sendMessage === 'function') global.sendMessage();
      }, 600);
    }
  }

  async function analyseExtractedText() {
    const text = (document.getElementById('ocrExtractedText').value || _ocrExtractedText).trim();
    if (!text) {
      const msg = 'No text found. Please type the relevant content from your report.';
      if (typeof global.showAppNotification === 'function') global.showAppNotification(msg, 'warning');
      else alert(msg);
      return;
    }

    closeImageModal();

    const chatWindow = document.getElementById('chatWindow');
    if (!chatWindow) return;

    const safePreview = esc(text.substring(0, 220));
    chatWindow.innerHTML += `
      <div class="bot-msg" style="border-left:3px solid #6366f1; background:#f5f3ff;">
        🔬 <strong>Uploaded Report OCR Preview</strong><br>
        <div style="background:#ede9fe; border-radius:8px; padding:10px; font-size:0.82rem; color:#4c1d95; max-height:90px; overflow:auto; margin-top:6px;">
          📄 "${safePreview}${text.length > 220 ? '…' : ''}"
        </div>
      </div>`;

    const pendingEl = document.createElement('div');
    pendingEl.className = 'bot-msg';
    pendingEl.textContent = '⏳ Analysing extracted report text with NeuroBuddyy.AI...';
    chatWindow.appendChild(pendingEl);
    chatWindow.scrollTop = chatWindow.scrollHeight;

    const keywords = text.toLowerCase().replace(/[^a-z\s]/g, ' ')
      .split(/\s+/).filter(w => w.length > 4);
    const suggestionQuery = [...new Set(keywords)].slice(0, 4).join(' ') || 'medical report';

    try {
      const authHeaders = await getHeaders({ 'Content-Type': 'application/json' });
      const [chatRes, sugRes] = await Promise.allSettled([
        fetch(`${getApiBase()}/api/chat`, {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({
            text: `Summarize & highlight key terms in this report text:\n\n${text.slice(0, 3000)}`
          })
        }),
        fetch(`${getApiBase()}/api/get-suggestions`, {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ query: suggestionQuery })
        })
      ]);

      pendingEl.remove();

      let summaryReply = '';
      let isEmergency = false;
      let suggestions = [];

      if (chatRes.status === 'fulfilled' && chatRes.value.ok) {
        const chatData = await chatRes.value.json();
        summaryReply = chatData.response || chatData.answer || '';
        isEmergency = Boolean(chatData.is_emergency);
        if (Array.isArray(chatData.suggestions)) {
          suggestions = chatData.suggestions;
        }
      }

      if (sugRes.status === 'fulfilled' && sugRes.value.ok) {
        const sugData = await sugRes.value.json();
        if (Array.isArray(sugData.suggestions) && sugData.suggestions.length > 0) {
          suggestions = [...new Set([...suggestions, ...sugData.suggestions])];
        }
      }

      const summaryDiv = document.createElement('div');
      summaryDiv.className = 'bot-msg';
      summaryDiv.style.cssText = isEmergency
        ? 'background:#fff5f5; border-left:4px solid #ef4444; padding:14px;'
        : 'background:#f5f3ff; border-left:3px solid #6366f1; padding:14px;';
      const formattedSummary = typeof global.formatBotMarkdown === 'function'
        ? global.formatBotMarkdown(summaryReply)
        : esc(summaryReply).replace(/\n/g, '<br>');
      summaryDiv.innerHTML = summaryReply
        ? `<strong style="color:${isEmergency ? '#b91c1c' : '#4c1d95'};">🧠 Report Key-Term Highlights:</strong><br><div style="margin-top:6px;font-size:0.9rem;line-height:1.55;">${formattedSummary}</div>`
        : `<strong style="color:#4c1d95;">🧠 Report Summary:</strong><br><span style="font-size:0.88rem;color:#374151;">Extracted text is ready. Ask any specific question about a lab value or symptom below, and review your full report with a licensed clinician.</span>`;
      chatWindow.appendChild(summaryDiv);

      if (isEmergency && typeof global.triggerSOSModal === 'function') {
        setTimeout(() => global.triggerSOSModal(summaryReply), 500);
      }

      if (suggestions.length > 0) {
        const containerDiv = document.createElement('div');
        containerDiv.className = 'bot-msg';
        containerDiv.style.cssText = 'background:#f5f3ff; border-left:3px solid #6366f1; padding:14px;';
        containerDiv.innerHTML = `
          <strong style="color:#4c1d95;">💡 Related Questions from your Report:</strong>
          <p style="font-size:0.83rem; color:#6b7280; margin:4px 0 10px;">Tap a question to explore further:</p>
        `;
        suggestions.slice(0, 6).forEach((q, i) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.style.cssText = 'display:block; width:100%; text-align:left; padding:9px 12px; margin:5px 0; background:white; border:1.5px solid #c4b5fd; border-radius:9px; cursor:pointer; font-size:0.88rem; color:#3730a3; transition:0.15s;';
          btn.textContent = `${i + 1}. ${q}`;
          btn.addEventListener('click', () => selectReportQuestion(q, btn));
          containerDiv.appendChild(btn);
        });
        chatWindow.appendChild(containerDiv);
      }
    } catch (err) {
      pendingEl.remove();
      console.warn('[OCR Analysis] Backend request failed:', err);
      chatWindow.innerHTML += `
        <div class="bot-msg" style="background:#fff5f5; border-left:3px solid #ef4444;">
          ⚠️ Could not reach the AI analysis endpoint right now. Please type your specific report value in the chat box below.
        </div>`;
    }

    chatWindow.scrollTop = chatWindow.scrollHeight;
  }

  global.handleFileUpload = handleFileUpload;
  global.closeImageModal = closeImageModal;
  global.analyseExtractedText = analyseExtractedText;
  global.selectReportQuestion = selectReportQuestion;
})(typeof window !== 'undefined' ? window : globalThis);
