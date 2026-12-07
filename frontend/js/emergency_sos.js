/**
 * NeuroBuddyy.AI — Modular Emergency SOS & Family Contact Workflow
 * Handles family SOS contact storage, zero-latency 108 dial UI,
 * backend SOS preparation with sms_uri, offline SMS fallback, and modals.
 */
(function (global) {
  function esc(str) {
    if (typeof global.sanitizeHTML === 'function') return global.sanitizeHTML(str);
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeHttpUrl(url) {
    if (typeof global.nbSanitizeHttpUrl === 'function') return global.nbSanitizeHttpUrl(url);
    const s = String(url || '').trim();
    return /^https?:\/\//i.test(s) ? s : '#';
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

  function nbGetSavedEmergencyContact() {
    try {
      const raw = localStorage.getItem('emergencyContact');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') {
          return {
            name: String(parsed.name || '').trim(),
            phone: String(parsed.phone || '').trim(),
            email: String(parsed.email || '').trim()
          };
        }
      }
    } catch (_) {}
    return { name: '', phone: '', email: '' };
  }

  function nbSaveEmergencyContactToStorage(contact) {
    const clean = {
      name: String((contact && contact.name) || '').trim(),
      phone: String((contact && contact.phone) || '').trim(),
      email: String((contact && contact.email) || '').trim()
    };
    try {
      localStorage.setItem('emergencyContact', JSON.stringify(clean));
    } catch (_) {}
    nbRefreshEmergencyContactUI();
    return clean;
  }

  function nbRefreshEmergencyContactUI() {
    const c = nbGetSavedEmergencyContact();
    const label = c.phone ? (c.name ? `${c.name} (${c.phone})` : c.phone) : 'Not set';
    const rightEl = document.getElementById('rightbarEmergencyContactStatus');
    if (rightEl) rightEl.textContent = label;
    const modalSummary = document.getElementById('sosConfirmContactSummary');
    if (modalSummary) {
      modalSummary.textContent = c.phone
        ? `Will prepare SMS for ${label}`
        : 'No family phone saved yet — enter one below or dial 108 above.';
    }
    const qName = document.getElementById('sosQuickContactName');
    const qPhone = document.getElementById('sosQuickContactPhone');
    if (qName && !qName.value && c.name) qName.value = c.name;
    if (qPhone && !qPhone.value && c.phone) qPhone.value = c.phone;
  }

  function nbSanitizeSmsUri(rawUri) {
    const u = String(rawUri || '').trim();
    return /^sms:[+\d][+\d\s\-]*(\?body=.*)?$/i.test(u) ? u : '';
  }

  function showEmergencyModal(type, title, message) {
    const existingModal = document.getElementById('emergencyModalOverlay');
    if (existingModal) existingModal.remove();

    const overlay = document.createElement('div');
    overlay.id = 'emergencyModalOverlay';
    overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.85);display:flex;justify-content:center;align-items:center;z-index:20000;backdrop-filter:blur(8px);animation:fadeIn 0.3s ease;';

    let backgroundColor, icon, showCloseButton;
    if (type === 'sending') {
      backgroundColor = 'linear-gradient(135deg, #3b82f6 0%, #2563eb 100%)';
      icon = '<div style="width: 80px; height: 80px; border: 6px solid rgba(255,255,255,0.3); border-top-color: white; border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 20px auto;"></div>';
      showCloseButton = false;
    } else if (type === 'success') {
      backgroundColor = 'linear-gradient(135deg, #10b981 0%, #059669 100%)';
      icon = '<div style="font-size: 5rem; margin-bottom: 15px;">✅</div>';
      showCloseButton = true;
    } else {
      backgroundColor = 'linear-gradient(135deg, #ef4444 0%, #dc2626 100%)';
      icon = '<div style="font-size: 5rem; margin-bottom: 15px;">❗</div>';
      showCloseButton = true;
    }

    overlay.innerHTML = `
      <div style="background: white; padding: 0; border-radius: 20px; max-width: 500px; width: 90%; box-shadow: 0 20px 60px rgba(0,0,0,0.4); animation: modalSlideUp 0.4s ease-out; overflow: hidden;">
        <div style="background: ${backgroundColor}; padding: 40px 30px; text-align: center;">
          ${icon}
          <h2 style="color: white; margin: 0; font-size: 1.8rem;">${esc(title)}</h2>
        </div>
        <div style="padding: 30px; text-align: center;">
          <div style="color: #374151; font-size: 1.02rem; line-height: 1.65; margin: 0;">${message}</div>
          ${showCloseButton ? `
            <button onclick="document.getElementById('emergencyModalOverlay').remove()" style="margin-top: 22px; padding: 14px 40px; background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%); color: white; border: none; border-radius: 10px; font-size: 1.05rem; font-weight: bold; cursor: pointer; transition: 0.3s; box-shadow: 0 4px 15px rgba(37,99,235,0.3);">
              Close
            </button>
          ` : ''}
        </div>
      </div>
    `;
    document.body.appendChild(overlay);
  }

  async function triggerEmergency() {
    const qName = (document.getElementById('sosQuickContactName')?.value || '').trim();
    const qPhone = (document.getElementById('sosQuickContactPhone')?.value || '').trim();
    let emergencyContact = nbGetSavedEmergencyContact();
    if (qName || qPhone) {
      emergencyContact = nbSaveEmergencyContactToStorage({
        name: qName || emergencyContact.name,
        phone: qPhone || emergencyContact.phone,
        email: emergencyContact.email
      });
    }

    const savedLocation = localStorage.getItem('userLocation');
    const savedHospital = localStorage.getItem('nearestHospital');
    let location = {};
    let hospital = null;
    try {
      location = savedLocation ? (JSON.parse(savedLocation) || {}) : {};
      hospital = savedHospital ? JSON.parse(savedHospital) : null;
    } catch (_) {}

    if (!location.state && !location.district && !emergencyContact.phone) {
      showEmergencyModal(
        'error',
        'Call 108 or Set Location',
        `<p style="margin-bottom:16px;">No hospital location or family SOS phone is saved yet. For immediate emergency help:</p>
         <a href="tel:108" style="display:block;padding:14px;background:#dc2626;color:white;border-radius:10px;font-weight:800;text-decoration:none;margin-bottom:10px;">📞 Dial 108 Now</a>
         <p style="font-size:0.85rem;color:#64748b;">Or set your district &amp; family contact in the right sidebar.</p>`
      );
      return;
    }

    let hospitalName = 'Nearest Hospital';
    if (Array.isArray(hospital) && hospital.length > 0) {
      hospitalName = hospital[0].hospital || hospital[0].name || 'Nearest Hospital';
    } else if (typeof hospital === 'object' && hospital !== null) {
      hospitalName = hospital.hospital || hospital.name || 'Nearest Hospital';
    } else if (typeof hospital === 'string') {
      hospitalName = hospital;
    }

    showEmergencyModal('sending', 'Preparing Emergency SOS...', 'Logging SOS alert and generating your emergency contact SMS &amp; 108 links.');

    try {
      const payload = {
        state: location.state || '',
        district: location.district || '',
        area: location.area || '',
        hospital: hospitalName,
        emergency_contact: emergencyContact,
        location: {
          state: location.state || '',
          district: location.district || '',
          area: location.area || ''
        }
      };

      const response = await fetch(`${getApiBase()}/api/emergency`, {
        method: 'POST',
        headers: await getHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload)
      });

      const result = await response.json();
      const safeNotice = esc(
        result.regulatory_notice ||
        'Direct national 108 dispatch is a future milestone pending official authorization; alerting your registered emergency contact and providing direct 108 dial.'
      );
      const safeSmsUri = nbSanitizeSmsUri(result.sms_uri);
      const contactLabel = emergencyContact.name || emergencyContact.phone || 'Registered Contact';

      if (result.success) {
        const refId = esc(result.reference_id || result.alert_id || 'SOS-ACTIVE');
        showEmergencyModal(
          'success',
          'SOS Alert Prepared!',
          `<p style="margin:0 0 12px;">SOS logged for <strong>${esc(hospitalName)}</strong> (Ref: <strong>${refId}</strong>).</p>
           <div style="display:flex;flex-direction:column;gap:10px;margin:14px 0;">
             <a href="tel:108" style="display:block;padding:14px;background:#dc2626;color:white;border-radius:10px;font-weight:800;text-decoration:none;">📞 Call 108 Ambulance Now</a>
             ${safeSmsUri ? `<a href="${safeSmsUri}" style="display:block;padding:13px;background:#0f766e;color:white;border-radius:10px;font-weight:700;text-decoration:none;">📱 Send SMS to ${esc(contactLabel)}</a>` : '<div style="padding:10px;background:#fef3c7;border-radius:8px;font-size:0.82rem;color:#92400e;">Tip: Add a family SOS phone in Profile to enable one-tap family SMS.</div>'}
           </div>
           <p style="font-size:0.82rem;color:#475569;background:#f8fafc;padding:10px;border-radius:8px;text-align:left;margin:0;">ℹ️ ${safeNotice}</p>`
        );
      } else {
        showEmergencyModal(
          'error',
          'Use Direct 108 / SMS',
          `<p style="margin-bottom:12px;">${esc(result.message || 'Unable to reach SOS dispatch logger.')}</p>
           <a href="tel:108" style="display:block;padding:14px;background:#dc2626;color:white;border-radius:10px;font-weight:800;text-decoration:none;margin-bottom:8px;">📞 Dial 108 Now</a>
           <p style="font-size:0.8rem;color:#64748b;margin:0;">${safeNotice}</p>`
        );
      }
    } catch (error) {
      console.error('Emergency error:', error);
      showEmergencyModal(
        'error',
        'Direct Emergency Actions',
        `<p style="margin-bottom:12px;">Unable to reach backend logger right now. Dial ambulance services directly:</p>
         <a href="tel:108" style="display:block;padding:14px;background:#dc2626;color:white;border-radius:10px;font-weight:800;text-decoration:none;">📞 Call 108 Immediately</a>`
      );
    }
  }

  function showEmergencyConfirmation() {
    if (typeof global.closeSidebar === 'function') global.closeSidebar();
    nbRefreshEmergencyContactUI();
    const confirmModal = document.getElementById('emergencyConfirmModal');
    if (confirmModal) {
      confirmModal.style.display = 'flex';
    } else if (confirm('Trigger SOS alert (or cancel to dial 108 directly)?')) {
      triggerEmergency();
    }
  }

  function cancelEmergency() {
    const confirmModal = document.getElementById('emergencyConfirmModal');
    if (confirmModal) confirmModal.style.display = 'none';
    showEmergencyModal('info', 'Cancelled', 'Emergency alert was not sent.');
    setTimeout(() => {
      const overlay = document.getElementById('emergencyModalOverlay');
      if (overlay) overlay.remove();
    }, 1800);
  }

  function offlineSOS() {
    let savedLocation = {};
    let hospital = null;
    try { savedLocation = JSON.parse(localStorage.getItem('userLocation') || '{}'); } catch (_) {}
    try {
      const raw = localStorage.getItem('nearestHospital');
      if (raw) {
        const parsed = JSON.parse(raw);
        hospital = Array.isArray(parsed) ? parsed[0] : parsed;
      }
    } catch (_) {}

    const locationStr = savedLocation.area
      ? `${savedLocation.area}, ${savedLocation.district}, ${savedLocation.state}`
      : 'Location not set in app';

    const savedContact = nbGetSavedEmergencyContact();
    const contactPhone = (savedContact.phone || '').replace(/\D/g, '');
    const hospitalPhone = (hospital?.phone || '').replace(/\D/g, '');
    const targetNumber = contactPhone.length >= 8 ? contactPhone : (hospitalPhone.length >= 10 ? hospitalPhone : '108');
    const hospitalName = hospital?.hospital || 'Emergency Services';

    const smsBody = encodeURIComponent(
      `🚨 NEUROLOGICAL EMERGENCY! Patient needs IMMEDIATE help at: ${locationStr}. Please send ambulance immediately. Sent via NEUROBUDDYY.AI`
    );
    showOfflineSOSModal(`sms:${targetNumber}?body=${smsBody}`, locationStr, targetNumber, hospitalName);
  }

  function showOfflineSOSModal(smsURI, locationStr, targetNumber, hospitalName) {
    const existing = document.getElementById('offlineSOSOverlay');
    if (existing) existing.remove();

    const overlay = document.createElement('div');
    overlay.id = 'offlineSOSOverlay';
    overlay.innerHTML = `
      <div style="background:white;border-radius:20px;max-width:480px;width:92%;box-shadow:0 25px 70px rgba(0,0,0,0.5);overflow:hidden;animation:glassSlideIn 0.38s cubic-bezier(0.34,1.56,0.64,1) both;">
        <div style="background:linear-gradient(135deg,#dc2626 0%,#991b1b 100%);padding:30px;text-align:center;">
          <div style="font-size:4rem;margin-bottom:8px;">📵</div>
          <h2 style="color:white;margin:0;font-size:1.6rem;">You Are Offline</h2>
          <p style="color:#fecaca;margin:8px 0 0 0;font-size:0.95rem;">Internet connection lost — SMS fallback activated</p>
        </div>
        <div style="padding:28px;">
          <div style="background:#fef3c7;border-left:4px solid #f59e0b;padding:14px;border-radius:8px;margin-bottom:20px;">
            <p style="margin:0;color:#92400e;font-size:0.9rem;">📍 <strong>Location:</strong> ${esc(locationStr)}</p>
            <p style="margin:6px 0 0 0;color:#92400e;font-size:0.9rem;">🏥 <strong>Hospital:</strong> ${esc(hospitalName)}</p>
            <p style="margin:6px 0 0 0;color:#92400e;font-size:0.9rem;">📞 <strong>Alert number:</strong> ${esc(targetNumber)}</p>
          </div>
          <div style="display:flex;flex-direction:column;gap:12px;">
            <a href="${nbSanitizeSmsUri(smsURI) || 'tel:108'}" style="display:flex;align-items:center;justify-content:center;gap:10px;padding:16px;background:linear-gradient(135deg,#dc2626 0%,#b91c1c 100%);color:white;border-radius:12px;font-weight:bold;font-size:1.05rem;text-decoration:none;">📱 Send Emergency SMS to ${esc(targetNumber)}</a>
            <a href="tel:108" style="display:flex;align-items:center;justify-content:center;gap:10px;padding:16px;background:linear-gradient(135deg,#2563eb 0%,#1d4ed8 100%);color:white;border-radius:12px;font-weight:bold;font-size:1.05rem;text-decoration:none;">📞 Call 108 (National Emergency)</a>
            <button onclick="document.getElementById('offlineSOSOverlay').remove()" style="padding:12px;background:#6b7280;color:white;border:none;border-radius:10px;font-size:0.95rem;cursor:pointer;font-weight:600;">Dismiss</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);
  }

  function confirmEmergency() {
    const confirmModal = document.getElementById('emergencyConfirmModal');
    if (confirmModal) confirmModal.style.display = 'none';
    if (!navigator.onLine) {
      offlineSOS();
      return;
    }
    triggerEmergency();
  }

  global.nbGetSavedEmergencyContact = nbGetSavedEmergencyContact;
  global.nbSaveEmergencyContactToStorage = nbSaveEmergencyContactToStorage;
  global.nbRefreshEmergencyContactUI = nbRefreshEmergencyContactUI;
  global.nbSanitizeSmsUri = nbSanitizeSmsUri;
  global.showEmergencyModal = showEmergencyModal;
  global.triggerEmergency = triggerEmergency;
  global.showEmergencyConfirmation = showEmergencyConfirmation;
  global.cancelEmergency = cancelEmergency;
  global.confirmEmergency = confirmEmergency;
  global.offlineSOS = offlineSOS;
  global.showOfflineSOSModal = showOfflineSOSModal;
  global._nbEmergencySafeUrl = safeHttpUrl;
})(typeof window !== 'undefined' ? window : globalThis);
