'use strict';
/**
 * NEUROBUDDYY.AI — Full-Website i18n Engine (English / हिन्दी / অসমীয়া)
 * --------------------------------------------------------------------
 * Single source of truth for ALL static + dynamic UI strings.
 *  - TRANSLATIONS: key -> {en, hi, as} with 100% key parity (verified by script).
 *  - EXTRA_PHRASES: normalized English phrase -> {hi, as} for dynamically
 *    rendered text (Symptoms Gallery catalog, SOS/demo modals, Loop Triage
 *    chips, Category-7 follow-up chips, consent banner, toasts/alerts).
 *  - Attribute-driven: [data-i18n], [data-i18n-html], [data-i18n-placeholder],
 *    [data-i18n-title], [data-i18n-aria].
 *  - Debounced MutationObserver phrase translator with an isTranslating
 *    guard; skips user/bot chat bubbles, <script>/<style>, .no-translate.
 *  - Persists in localStorage (nb_lang + nb_unified_lang), sets
 *    documentElement.lang / data-lang immediately on load (pre-paint).
 *  - Listens to the unified store event 'nb:language-change' so the topbar
 *    Auto|EN|HI|AS menu drives this engine and the legacy LC controller.
 * Node (verification): module.exports = { TRANSLATIONS, EXTRA_PHRASES, ... }
 */

(function () {
'use strict';
var TRANSLATIONS = {
  /* ── Legacy keys (were inline in index.html; kept identical en values) ── */
  brand: { en: '🧠 NEURO BUDDYY', hi: '🧠 न्यूरो बडी', as: '🧠 নিউৰ' + ' বাডি' },
  welcome_title: { en: 'Welcome to NEUROBUDDYY.AI', hi: 'NEUROBUDDYY.AI में आपका स्वागत है', as: 'NEUROBUDDYY.AI-লৈ স্বাগতম' },
  welcome_subtitle: { en: 'Are you a healthcare professional or a patient?', hi: 'क्या आप एक स्वास्थ्य पेशेवर हैं या एक मरीज़?', as: 'আপুনি স্বাস্থ্য পেছাদাৰ নে ৰোগী?' },
  role_doctor: { en: "👨‍⚕️ I'm a Doctor", hi: '👨‍⚕️ मैं एक डॉक्टर हूँ', as: '👨‍⚕️ মই এজন চিকিৎসক' },
  role_patient: { en: "🧑‍🤝‍🧑 I'm a Patient (Login/Register)", hi: '🧑‍🤝‍🧑 मैं एक मरीज़ हूँ (लॉगिन/पंजीकरण)', as: '🧑‍🤝‍🧑 মই এজন ৰোগী (লগইন/পঞ্জীয়ন)' },
  role_guest: { en: '👤 Continue as Guest (No Login Required)', hi: '👤 अतिथि के रूप में जारी रखें (लॉगिन आवश्यक नहीं)', as: '👤 অতিথি হিচাপে আগবাঢ়ক (লগইন নালাগে)' },
  welcome_benefits: { en: '<strong>Benefits of Creating an Account:</strong><br>~ Access consultation history from any device<br>~ Save chat history permanently<br>~ Faster future consultations', hi: '<strong>अकाउंट बनाने के फायदे:</strong><br>~ किसी भी डिवाइस से परामर्श इतिहास देखें<br>~ चैट इतिहास स्थायी रूप से सहेजें<br>~ आगे के परामर्श तेज़ी से करें', as: '<strong>একাউণ্ট বনোৱাৰ সুবিধা:</strong><br>~ যিকোনো ডিভাইচৰ পৰা পৰামৰ্শৰ ইতিহাস চাওক<br>~ চেট ইতিহাস স্থায়ীভাৱে সংৰক্ষণ কৰক<br>~ ভৱিষ্যতৰ পৰামৰ্শ দ্ৰুততাৰে কৰক' },
  patient_login_title: { en: 'Patient Login', hi: 'मरीज़ लॉगिन', as: 'ৰোগীৰ লগইন' },
  patient_login_subtitle: { en: 'Access your consultation history', hi: 'अपना परामर्श इतिहास देखें', as: 'আপোনাৰ পৰামৰ্শৰ ইতিহাস চাওক' },
  google_signin: { en: 'Continue with Google', hi: 'Google से जारी रखें', as: 'Google ৰে আগবাঢ়ক' },
  label_email: { en: 'Email', hi: 'ईमेल', as: 'ইমেইল' },
  label_password: { en: 'Password', hi: 'पासवर्ड', as: 'পাছৱৰ্ড' },
  forgot_password: { en: 'Forgot Password?', hi: 'पासवर्ड भूल गए?', as: 'পাছৱৰ্ড পাহৰিলে?' },
  btn_login: { en: 'Login', hi: 'लॉगिन', as: 'লগইন' },
  btn_cancel: { en: 'Cancel', hi: 'रद्द करें', as: 'বাতিল কৰক' },
  no_account: { en: "Don't have an account?", hi: 'कोई अकाउंट नहीं है?', as: 'একাউণ্ট নাই নেকি?' },
  register_here: { en: 'Register here', hi: 'यहाँ पंजीकरण करें', as: 'ইয়াত পঞ্জীয়ন কৰক' },
  greeting_response: { en: '👋 Hello! I am NeuroBuddyy.AI. Please describe your health symptoms or ask a medical question!', hi: '👋 नमस्ते! मैं NeuroBuddyy.AI हूँ। कृपया अपने स्वास्थ्य लक्षण बताएं या कोई चिकित्सा प्रश्न पूछें!', as: '👋 নমস্কাৰ! মই NeuroBuddyy.AI। অনুগ্ৰহ কৰি আপোনাৰ স্বাস্থ্যৰ লক্ষণ বৰ্ণনা কৰক বা চিকিৎসা প্ৰশ্ন সোধক!' },
  unclear_symptoms: { en: "I'm having trouble understanding. Could you please rephrase your symptoms or provide more details?", hi: 'मुझे समझने में परेशानी हो रही है। क्या आप अपने लक्षण फिर से बता सकते हैं या अधिक विवरण दे सकते हैं?', as: 'মই বুজিবলৈ অসুবিধা পাইছো। অনুগ্ৰহ কৰি আপোনাৰ লক্ষণসমূহ আকৌ কওক বা অধিক বিৱৰণ দিয়ক?' },
  generic_unwell: { en: 'Where are you feeling unwell? Are you experiencing a headache, fever, or any other specific pain?', hi: 'आपको कहाँ तकलीफ़ हो रही है? क्या आपको सिर दर्द, बुखार या कोई अन्य विशिष्ट दर्द है?', as: 'আপুনি ক’ত অস্বস্তি অনুভৱ কৰিছে? আপোনাৰ মূৰৰ বিষ, জ্বৰ নে আন কোনো নিৰ্দিষ্ট বিষ হৈছে নেকি?' },
  chat_greeting: { en: "👋 Hello dear! Type your health question below and I'll help you find answers.", hi: '👋 नमस्ते! नीचे अपना स्वास्थ्य प्रश्न लिखें, मैं आपको उत्तर खोजने में मदद करूँगा।', as: '👋 নমস্কাৰ! তলত আপোনাৰ স্বাস্থ্য প্ৰশ্ন লিখক, মই উত্তৰ বিচাৰি পোৱাত সহায় কৰিম।' },
  suggestions_title: { en: '💡 Related Questions (tap or press Enter to ask):', hi: '💡 संबंधित प्रश्न (पूछने के लिए टैप करें या Enter दबाएं):', as: '💡 সম্পৰ্কিত প্ৰশ্নসমূহ (সোধিবলৈ টেপ কৰক বা Enter টিপক):' },
  chat_placeholder: { en: 'Type your health question here...', hi: 'यहाँ अपना स्वास्थ्य प्रश्न लिखें...', as: 'ইয়াত আপোনাৰ স্বাস্থ্য প্ৰশ্ন লিখক...' },
  btn_send: { en: '⬆️', hi: '⬆️ भेजें', as: '⬆️ পঠাওক' },
  btn_emergency: { en: '🚨 Emergency SOS', hi: '🚨 आपातकालीन SOS', as: '🚨 জৰুৰীকালীন SOS' },
  hospital_setup_title: { en: '🏥 Setup Nearest Hospital', hi: '🏥 निकटतम अस्पताल सेट करें', as: '🏥 ওচৰৰ চিকিৎসালয় ঠিক কৰক' },
  btn_save_location: { en: '💾 Save Location', hi: '💾 स्थान सहेजें', as: '💾 ঠিকনা সংৰক্ষণ কৰক' },
  menu_history: { en: '🕒 History ▾', hi: '🕒 इतिहास ▾', as: '🕒 ইতিহাস ▾' },
  menu_chat_history: { en: '💬 Chat History', hi: '💬 चैट इतिहास', as: '💬 চেট ইতিহাস' },
  menu_patient_history: { en: '👥 Patient History', hi: '👥 मरीज़ का इतिहास', as: '👥 ৰোগীৰ ইতিহাস' },
  menu_neuro_history: { en: '🧠 NeuroScore History', hi: '🧠 न्यूरोस्कोर इतिहास', as: '🧠 নিউৰোস্ক' + 'ৰৰ ইতিহাস' },
  menu_symptoms: { en: '🖼️ Symptoms Gallery', hi: '🖼️ लक्षणों की गैलरी', as: '🖼️ লক্ষণ গেলেৰী' },
  menu_scan_report: { en: '🔬 Scan Report / Rx (OCR)', hi: '🔬 मेडिकल रिपोर्ट / पर्चा स्कैन (OCR)', as: '🔬 ৰিপ’ৰ্ট / প্ৰেছক্ৰিপচন স্কেন (OCR)' },
  menu_neuroscore: { en: '🧠 NeuroScore Assessment', hi: '🧠 न्यूरोस्कोर मूल्यांकन', as: '🧠 নিউৰোস্ক' + 'ৰৰ মূল্যায়ন' },
  menu_emergency: { en: '🚨 Emergency SOS', hi: '🚨 आपातकालीन SOS', as: '🚨 জৰুৰীকালীন SOS' },
  menu_connect_doctor: { en: '👤 Connect Doctor', hi: '👤 डॉक्टर से जुड़ें', as: '👤 চিকিৎসকৰ সৈতে সংযোগ কৰক' },
  menu_hospital_locator: { en: '🏥 Hospital Locator', hi: '🏥 अस्पताल लोकेटर', as: '🏥 চিকিৎসালয় বিচাৰক' },
  menu_settings: { en: '⚙️ Settings ▼', hi: '⚙️ सेटिंग्स ▼', as: '⚙️ ছেটিংছ ▼' },
  menu_about: { en: 'ℹ️ About', hi: 'ℹ️ हमारे बारे में', as: 'ℹ️ আমাৰ বিষয়ে' },
  menu_profile: { en: '👤 My Profile', hi: '👤 मेरी प्रोफ़ाइल', as: '👤 মোৰ প্ৰফাইল' },
  menu_login: { en: '🔐 Login', hi: '🔐 लॉगिन', as: '🔐 লগইন' },
  menu_install: { en: '📲 Install App', hi: '📲 ऐप इंस्टॉल करें', as: '📲 এপ ইনষ্টল কৰক' },
  panel_chat_history: { en: '📜 Chat History', hi: '📜 चैट इतिहास', as: '📜 চেট ইতিহাস' },
  menu_patient_list: { en: '👤 Patient List', hi: '👤 मरीज़ की सूची', as: '👤 ৰোগীৰ তালিকা' },
  loading_doctors: { en: 'Loading doctors...', hi: 'डॉक्टरों को लोड किया जा रहा है...', as: 'চিকিৎসকসকলক ল’ড কৰা হৈছে...' },
  connection_error: { en: 'Connection error...', hi: 'कनेक्शन त्रुटि...', as: 'সংযোগ ত্ৰুটি...' },
  no_matching_questions: { en: 'No matching questions found.', hi: 'कोई मेल खाने वाला प्रश्न नहीं मिला।', as: 'কোনো মিল থকা প্ৰশ্ন পোৱা নগ’ল।' },
  did_you_mean: { en: 'Did you mean:', hi: 'क्या आपका मतलब था:', as: 'আপুনি বুজাব বিচাৰিছে নেকি:' },
  menu_change_password: { en: '🔑 Change Password', hi: '🔑 पासवर्ड बदलें', as: '🔑 পাছৱৰ্ড সলনি কৰক' },

  /* ── Header / topbar / PWA banner ── */
  nav_open_menu: { en: 'Open navigation menu', hi: 'नेविगेशन मेनू खोलें', as: 'নেভিগেশ্যন মেনু খোলক' },
  brand_home_aria: { en: 'NEURO BUDDYY — Return to main view', hi: 'NEURO BUDDYY — मुख्य दृश्य पर लौटें', as: 'NEURO BUDDYY — মূল দৃশ্যলৈ ঘূৰি যাওক' },
  lang_change_title: { en: 'Change language', hi: 'भाषा बदलें', as: 'ভাষা সলনি কৰক' },
  lang_options_aria: { en: 'Language options', hi: 'भाषा विकल्प', as: 'ভাষাৰ বিকল্প' },
  lang_auto_sub: { en: 'English UI · Auto chat (EN/HI/AS)', hi: 'अंग्रेज़ी इंटरफ़ेस · ऑटो चैट (EN/HI/AS)', as: 'ইংৰাজী ইণ্টাৰফেচ · স্বয়ংক্ৰিয় চেট (EN/HI/AS)' },
  lang_en_sub: { en: 'Full interface & chat in English', hi: 'पूरा इंटरफ़ेस और चैट अंग्रेज़ी में', as: 'সম্পূৰ্ণ ইণ্টাৰফেচ আৰু চেট ইংৰাজীত' },
  lang_as_sub: { en: 'অসমীয়া (Assamese)', hi: 'असमिया (অসমীয়া)', as: 'অসমীয়া' },
  lang_hi_sub: { en: 'हिन्दी (Hindi)', hi: 'हिन्दी', as: 'হিন্দী (Hindi)' },
  install_banner_text: { en: '⚡ Fast offline symptom triage & SOS — zero app store barrier', hi: '⚡ तेज़ ऑफ़लाइन लक्षण जांच और SOS — ऐप स्टोर की ज़रूरत नहीं', as: '⚡ দ্ৰুত অফলাইন লক্ষণ পৰীক্ষা আৰু SOS — এপ ষ্ট’ৰৰ প্ৰয়োজন নাই' },
  install_app_small: { en: '📲 Install App (< 3 MB)', hi: '📲 ऐप इंस्टॉल करें (< 3 MB)', as: '📲 এপ ইনষ্টল কৰক (< 3 MB)' },
  install_dismiss_aria: { en: 'Dismiss install banner', hi: 'इंस्टॉल बैनर हटाएं', as: 'ইনষ্টল বেনাৰ আঁতৰাওক' },
  guest_status: { en: 'Guest', hi: 'अतिथि', as: 'অতিথি' },
  user_status: { en: 'User', hi: 'उपयोगकर्ता', as: 'ব্যৱহাৰকাৰী' },
  generic_loading: { en: 'Loading...', hi: 'लोड हो रहा है...', as: 'ল’ড হৈছে...' },
  generic_close: { en: 'Close', hi: 'बंद करें', as: 'বন্ধ কৰক' },
  /* ── Mobile chat viewport: status strip minimize / suggestions ── */
  nb_status_minimize: { en: 'Minimize status bar', hi: 'स्थिति बार छोटा करें', as: 'অৱস্থা বাৰ সৰু কৰক' },
  nb_status_expand: { en: 'Expand status & consultation bar', hi: 'स्थिति और परामर्श बार फैलाएं', as: 'অৱস্থা আৰু পৰামৰ্শ বাৰ বিস্তাৰ কৰক' },
  nb_suggestions: { en: 'Suggestions', hi: 'सुझाव', as: 'পৰামৰ্শ' },
  nb_status_label: { en: 'Status', hi: 'स्थिति', as: 'অৱস্থা' },
  nb_suggestions_dismiss: { en: 'Dismiss suggestions', hi: 'सुझाव हटाएं', as: 'পৰামৰ্শ আঁতৰাওক' },
  nb_sug_cat_medical: { en: 'Medical', hi: 'चिकित्सा', as: 'চিকিৎসা' },
  nb_sug_cat_wellbeing: { en: 'Well-Being', hi: 'कल्याण', as: 'সুস্থতা' },
  nb_sug_cat_about: { en: 'About', hi: 'जानकारी', as: 'সম্পৰ্কে' },
  nb_sug_cat_emergency: { en: 'Emergency', hi: 'आपातकाल', as: 'জৰুৰীকালীন' },
  /* ── Doctor badges / consultation steps (Connect Doctor) ── */
  doctor_badge_official: { en: 'Official · Owner', hi: 'आधिकारिक · स्वामी', as: 'আধিকাৰিক · স্বত্বাধিকাৰী' },
  doctor_badge_demo: { en: 'Demo · Test Clinician', hi: 'डेमो · टेस्ट क्लीनिशियन', as: 'ডেমো · টেষ্ট চিকিৎসক' },
  doctor_badge_verified: { en: 'Verified Clinician', hi: 'सत्यापित क्लीनिशियन', as: 'যাচাইকৃত চিকিৎসক' },
  doctor_details_title: { en: 'Doctor Details', hi: 'डॉक्टर का विवरण', as: 'চিকিৎসকৰ বিৱৰণ' },
  consult_steps_title: { en: 'Consultation Steps', hi: 'परामर्श के चरण', as: 'পৰামৰ্শৰ পদক্ষেপসমূহ' },
  consult_step1: { en: 'Step 1: Review the doctor details and prepare your symptoms', hi: 'चरण 1: डॉक्टर का विवरण देखें और अपने लक्षण तैयार करें', as: 'পদক্ষেপ ১: চিকিৎসকৰ বিৱৰণ চাওক আৰু আপোনাৰ লক্ষণসমূহ সাজু কৰক' },
  consult_step2_signed_in: { en: 'Step 2: You are signed in — continue to connect', hi: 'चरण 2: आप साइन-इन हैं — जुड़ने के लिए आगे बढ़ें', as: 'পদক্ষেপ ২: আপুনি ছাইন-ইন হৈ আছে — সংযোগ কৰিবলৈ আগবাঢ়ক' },
  consult_step2_guest: { en: 'Step 2: Sign in to consult this doctor', hi: 'चरण 2: इस डॉक्टर से परामर्श के लिए साइन-इन करें', as: 'পদক্ষেপ ২: এই চিকিৎসকৰ সৈতে পৰামৰ্শ কৰিবলৈ ছাইন-ইন কৰক' },
  consult_step3: { en: 'Step 3: Send the consultation request / connect directly', hi: 'चरण 3: परामर्श अनुरोध भेजें / सीधे जुड़ें', as: 'পদক্ষেপ ৩: পৰামৰ্শ অনুৰোধ পঠাওক / পোনপটীয়াকৈ সংযোগ কৰক' },
  consult_demo_notice: { en: 'This is a demonstration profile and is not available for real consultations.', hi: 'यह एक प्रदर्शन प्रोफ़ाइल है और वास्तविक परामर्श के लिए उपलब्ध नहीं है।', as: 'এইটো এটা প্ৰদৰ্শন প্ৰফাইল আৰু প্ৰকৃত পৰামৰ্শৰ বাবে উপলব্ধ নহয়।' },
  consult_guest_notice: { en: 'You are browsing as a guest. Sign in to send a consultation request.', hi: 'आप अतिथि के रूप में देख रहे हैं। परामर्श अनुरोध भेजने के लिए साइन-इन करें।', as: 'আপুনি অতিথি হিচাপে চাই আছে। পৰামৰ্শ অনুৰোধ পঠাবলৈ ছাইন-ইন কৰক।' },
  btn_signin_to_consult: { en: 'Sign In to Consult', hi: 'परामर्श के लिए साइन-इन करें', as: 'পৰামৰ্শ কৰিবলৈ ছাইন-ইন কৰক' },
  btn_back_short: { en: '← Back', hi: '← पीछे', as: '← পিছলৈ' },
  back_to_doctors: { en: 'Back to Doctors', hi: 'डॉक्टरों पर वापस जाएं', as: 'চিকিৎসকসকললৈ ঘূৰি যাওক' },
  doctor_field_name: { en: 'Clinician Name', hi: 'क्लीनिशियन का नाम', as: 'চিকিৎসকৰ নাম' },
  doctor_field_specialty: { en: 'Specialty', hi: 'विशेषज्ञता', as: 'বিশেষজ্ঞতা' },
  doctor_field_status: { en: 'Current Status', hi: 'वर्तमान स्थिति', as: 'বৰ্তমান অৱস্থা' },
  doctor_status_available: { en: 'Available Now', hi: 'अभी उपलब्ध', as: 'এতিয়া উপলব্ধ' },
  doctor_status_engaged: { en: 'Currently Engaged', hi: 'अभी व्यस्त', as: 'এতিয়া ব্যস্ত' },
  doctor_status_offline: { en: 'Offline', hi: 'ऑफ़लाइन', as: 'অফলাইন' },
  generic_cancel_x: { en: '✖️ Cancel', hi: '✖️ रद्द करें', as: '✖️ বাতিল কৰক' },
  menu_dark_mode: { en: '🌓 Dark Mode', hi: '🌓 डार्क मोड', as: '🌓 গাঢ় মোড' },
  menu_theme_settings: { en: 'Theme', hi: 'थीम', as: 'থীম' },

  /* ── Sidebar panels / chat history panel ── */
  panel_new_chat: { en: '✨ New Chat', hi: '✨ नई चैट', as: '✨ নতুন চেট' },
  panel_clear_history: { en: '🗑️ Clear History', hi: '🗑️ इतिहास साफ़ करें', as: '🗑️ ইতিহাস মচক' },
  panel_close_aria: { en: 'Close sidebar', hi: 'साइडबार बंद करें', as: 'পাৰ্শ্ববাৰ্ট বন্ধ কৰক' },

  /* ── ESP vitals ── */
  vitals_live: { en: 'Live ESP Vitals', hi: 'लाइव ESP वाइटल्स', as: 'লাইভ ESP ভাইটেলছ' },
  vitals_demo: { en: 'Demo', hi: 'डेमो', as: 'ডেমো' },
  vitals_normal: { en: 'Normal', hi: 'सामान्य', as: 'সাধাৰণ' },
  vitals_show: { en: 'Show', hi: 'दिखाएं', as: 'দেখুৱাওক' },
  vitals_heart_rate: { en: 'Heart Rate', hi: 'हृदय गति', as: 'হৃদস্পন্দন' },
  vitals_waiting_finger: { en: 'Waiting for finger', hi: 'उंगली की प्रतीक्षा है', as: 'আঙুলিৰ বাবে অপেক্ষা' },
  vitals_temperature: { en: 'Temperature', hi: 'तापमान', as: 'উষ্ণতা' },
  vitals_dht11: { en: 'DHT11 sensor', hi: 'DHT11 सेंसर', as: 'DHT11 ছেন্সৰ' },
  vitals_oxygen: { en: 'Oxygen saturation', hi: 'ऑक्सीजन संतृप्ति', as: 'অক্সিজেনৰ সম্পৃক্ততা' },
  vitals_gps: { en: 'GPS Location', hi: 'GPS स्थान', as: 'GPS অৱস্থান' },
  vitals_default: { en: 'Default', hi: 'डिफ़ॉल्ट', as: 'ডিফল্ট' },
  vitals_map: { en: 'Map', hi: 'मानचित्र', as: 'মানচিত্ৰ' },
  vitals_watch_connection: { en: 'Watch Connection', hi: 'घड़ी कनेक्शन', as: 'ঘড়ীৰ সংযোগ' },
  vitals_login_sync: { en: 'Log in to sync your ESP8266 watch', hi: 'अपनी ESP8266 घड़ी सिंक करने के लिए लॉगिन करें', as: 'আপোনাৰ ESP8266 ঘড়ী ছিংক কৰিবলৈ লগইন কৰক' },
  vitals_sync_now: { en: 'Sync Now', hi: 'अभी सिंक करें', as: 'এতিয়া ছিংক কৰক' },
  vitals_unlink: { en: 'Unlink', hi: 'अनलिंक करें', as: 'আনলিংক কৰক' },
  vitals_display_mode: { en: 'Display Mode', hi: 'डिस्प्ले मोड', as: 'প্ৰদৰ্শন মোড' },
  vitals_compact_bar: { en: 'Compact Bar', hi: 'छोटी पट्टी', as: 'সংকুচিত বাৰ' },
  vitals_pin_screen: { en: 'Pin on Screen', hi: 'स्क्रीन पर पिन करें', as: 'স্ক্ৰীণত পিন কৰক' },
  vitals_family_alert: { en: 'Family Alert', hi: 'परिवार अलर्ट', as: 'পৰিয়াল সতৰ্কতা' },
  vitals_guide: { en: 'Guide', hi: 'गाइड', as: 'গাইড' },
  vitals_rules_log: { en: 'Rules & Log', hi: 'नियम और लॉग', as: 'নিয়ম আৰু লগ' },
  vitals_ask_ai: { en: 'Ask AI', hi: 'AI से पूछें', as: 'AI-ক সোধক' },
  vitals_device_id_ph: { en: 'Device ID (e.g. NB-MODEL-01)', hi: 'डिवाइस ID (जैसे NB-MODEL-01)', as: 'ডিভাইচ ID (যেনে NB-MODEL-01)' },
  vitals_pairing_ph: { en: 'Pairing Code (e.g. 749215)', hi: 'पेयरिंग कोड (जैसे 749215)', as: 'পেয়াৰিং ক’ড (যেনে 749215)' },
  vitals_judge_demo: { en: '🎬 Judge Demo Simulator', hi: '🎬 जज डेमो सिम्युलेटर', as: '🎬 জজ ডেমো ছিমুলেটৰ' },
  vitals_ready_sim: { en: 'Ready (hardware-independent simulation)', hi: 'तैयार (हार्डवेयर-रहित सिम्युलेशन)', as: 'সাজু (হাৰ্ডৱেৰ-বিহীন ছিমুলেশ্যন)' },
  vitals_normal_stream: { en: '🟢 Normal Stream', hi: '🟢 सामान्य स्ट्रीम', as: '🟢 সাধাৰণ ষ্ট্ৰীম' },
  vitals_sensor_glitch: { en: '⚡ Sensor Glitch Spike', hi: '⚡ सेंसर गड़बड़ी स्पाइक', as: '⚡ ছেন্সৰ ত্ৰুটি স্পাইক' },
  vitals_moderate_fever_demo: { en: '🟡 Moderate Fever (101.8°F → Level 1)', hi: '🟡 मध्यम बुखार (101.8°F → स्तर 1)', as: '🟡 মধ্যমীয়া জ্বৰ (101.8°F → স্তৰ 1)' },
  vitals_critical_demo: { en: '🔴 Critical Emergency (104.2°F + 138 BPM → 10s Countdown → Level 3 SOS)', hi: '🔴 गंभीर आपातकाल (104.2°F + 138 BPM → 10 सेकंड काउंटडाउन → स्तर 3 SOS)', as: '🔴 সংকটজনক জৰুৰী অৱস্থা (104.2°F + 138 BPM → 10 ছেকেণ্ড কাউণ্টডাউন → স্তৰ 3 SOS)' },
  vitals_stop_demo: { en: '⏹ Stop Demo', hi: '⏹ डेमो रोकें', as: '⏹ ডেমো বন্ধ কৰক' },
  vitals_family_contact: { en: '👪 Emergency Family Contact:', hi: '👪 आपातकालीन परिवार संपर्क:', as: '👪 জৰুৰীকালীন পৰিয়ালৰ যোগাযোগ:' },
  vitals_family_contact_hint: { en: '(Used for Level 1/2/3 Gmail & 1-Tap Call/SMS)', hi: '(स्तर 1/2/3 Gmail और 1-टैप कॉल/SMS के लिए)', as: '(স্তৰ 1/2/3 Gmail আৰু 1-টেপ কল/SMS ৰ বাবে)' },
  vitals_save_contact: { en: 'Save Contact', hi: 'संपर्क सहेजें', as: 'যোগাযোগ সংৰক্ষণ কৰক' },
  vitals_how_monitor: { en: '📖 How to Monitor Your Health with the Physical Model:', hi: '📖 भौतिक मॉडल से अपने स्वास्थ्य की निगरानी कैसे करें:', as: '📖 ভৌতিক মডেলৰে আপোনাৰ স্বাস্থ্য কেনেকৈ নিৰীক্ষণ কৰিব:' },
  vitals_waiting_live: { en: 'Waiting for live ESP measurements...', hi: 'लाइव ESP मापन की प्रतीक्षा है...', as: 'লাইভ ESP জোখৰ বাবে অপেক্ষা...' },
  vitals_no_packets: { en: 'No packets yet', hi: 'अभी कोई पैकेट नहीं', as: 'এতিয়াও কোনো পেকেট নাই' },
  vitals_ambient: { en: 'Ambient', hi: 'परिवेश', as: 'পৰিৱেশ' },
  vitals_reset_alert: { en: 'Reset Alert', hi: 'अलर्ट रीसेट करें', as: 'সতৰ্কতা ৰিছেট কৰক' },
  vitals_cancel_false: { en: 'Cancel False Alarm', hi: 'झूठा अलार्म रद्द करें', as: 'মিছা সতৰ্কতা বাতিল কৰক' },
  vitals_call_family_now: { en: '📞 Call Family Now', hi: '📞 परिवार को अभी कॉल करें', as: '📞 এতিয়া পৰিয়ালক কল কৰক' },
  vitals_call_108_amb: { en: '🚑 Call 108 Ambulance', hi: '🚑 108 एम्बुलेंस बुलाएं', as: '🚑 108 এম্বুলেন্স মাতক' },
  vitals_offline_gps_sms: { en: '💬 Offline GPS SMS', hi: '💬 ऑफ़लाइन GPS SMS', as: '💬 অফলাইন GPS SMS' },
  vitals_dismiss: { en: 'Dismiss', hi: 'ख़ारिज करें', as: 'বাতিল কৰক' },
  vitals_urgent_alert: { en: '🚨 Urgent UI Alert', hi: '🚨 तत्काल अलर्ट', as: '🚨 জৰুৰী সতৰ্কতা' },
  vitals_family_gmail_ph: { en: 'Family Gmail (optional)', hi: 'परिवार Gmail (वैकल्पिक)', as: 'পৰিয়ালৰ Gmail (ঐচ্ছিক)' },
  vitals_family_phone_ph: { en: 'Family Phone (+91...)', hi: 'परिवार फ़ोन (+91...)', as: 'পৰিয়ালৰ ফোন (+91...)' },
  vitals_open_aria: { en: 'Open Live ESP Vitals', hi: 'लाइव ESP वाइटल्स खोलें', as: 'লাইভ ESP ভাইটেলছ খোলক' },
  vitals_close_aria: { en: 'Close Live ESP Vitals', hi: 'लाइव ESP वाइटल्स बंद करें', as: 'লাইভ ESP ভাইটেলছ বন্ধ কৰক' },
  vitals_collapse_aria: { en: 'Collapse Live ESP Vitals strip', hi: 'लाइव ESP वाइटल्स पट्टी छोटी करें', as: 'লাইভ ESP ভাইটেলছ বাৰ সংকুচিত কৰক' },

  /* ── Chat chrome ── */
  chat_online: { en: 'Online', hi: 'ऑनलाइन', as: 'অনলাইন' },
  chat_typing: { en: "✍️ You're typing...", hi: '✍️ आप टाइप कर रहे हैं...', as: '✍️ আপুনি লিখি আছে...' },
  chat_symptom_check: { en: '🩺 Symptom Check', hi: '🩺 लक्षण जांच', as: '🩺 লক্ষণ পৰীক্ষা' },
  chat_end_consultation: { en: '✅ End Consultation', hi: '✅ परामर्श समाप्त करें', as: '✅ পৰামৰ্শ শেষ কৰক' },
  chat_simulate_followup: { en: '⏱️ Simulate 6h Follow-Up', hi: '⏱️ 6 घंटे बाद का फॉलो-अप देखें', as: '⏱️ 6 ঘণ্টাৰ পিছৰ ফ’লো-আপ চাওক' },
  chat_analysing: { en: '⌛ Analysing symptoms...', hi: '⌛ लक्षणों का विश्लेषण हो रहा है...', as: '⌛ লক্ষণ বিশ্লেষণ হৈছে...' },
  chat_connecting: { en: '⏳ Connecting to server (waking up backend, please wait)...', hi: '⏳ सर्वर से जुड़ रहे हैं (बैकएंड जाग रहा है, कृपया प्रतीक्षा करें)...', as: '⏳ ছাৰ্ভাৰৰ সৈতে সংযোগ হৈছে (বেকএণ্ড জাগি আছে, অনুগ্ৰহ কৰি অপেক্ষা কৰক)...' },
  chat_voice_input_aria: { en: 'Voice input', hi: 'आवाज़ इनपुट', as: 'ভইচ ইনপুট' },
  chat_send_aria: { en: 'Send message', hi: 'संदेश भेजें', as: 'বাৰ্তা পঠাওক' },
  chat_input_aria: { en: 'Type your health question', hi: 'अपना स्वास्थ्य प्रश्न लिखें', as: 'আপোনাৰ স্বাস্থ্য প্ৰশ্ন লিখক' },
  chat_conversation_aria: { en: 'Chat conversation', hi: 'चैट वार्तालाप', as: 'চেট কথোপকথন' },
  chat_suggestions_aria: { en: 'Question suggestions', hi: 'प्रश्न सुझाव', as: 'প্ৰশ্নৰ পৰামৰ্শ' },
  chat_controls_aria: { en: 'Chat Controls', hi: 'चैट नियंत्रण', as: 'চেট নিয়ন্ত্ৰণ' },
  chat_symptom_check_aria: { en: 'Start structured clinical symptom check', hi: 'संरचित नैदानिक लक्षण जांच शुरू करें', as: 'সংৰচিত চিকিৎসা লক্ষণ পৰীক্ষা আৰম্ভ কৰক' },
  chat_end_consult_aria: { en: 'Finalize consultation & send family summary if moderate', hi: 'परामर्श समाप्त करें और मध्यम स्थिति में परिवार सारांश भेजें', as: 'পৰামৰ্শ শেষ কৰি মধ্যম অৱস্থাত পৰিয়াল সাৰাংশ পঠাওক' },
  chat_6h_aria: { en: 'Judge Demo: Simulate 6h follow-up re-check', hi: 'डेमो: 6 घंटे बाद की पुनः जांच देखें', as: 'ডেমো: 6 ঘণ্টাৰ পিছৰ পুনৰ পৰীক্ষা চাওক' },
  emergency_sos_aria: { en: 'Send emergency SOS alert', hi: 'आपातकालीन SOS अलर्ट भेजें', as: 'জৰুৰীকালীন SOS সতৰ্কতা পঠাওক' },
  mic_listening: { en: 'Listening (click to stop)...', hi: 'सुन रहे हैं (रोकने के लिए क्लिक करें)...', as: 'শুনি আছে (বন্ধ কৰিবলৈ ক্লিক কৰক)...' },
  mic_not_supported: { en: 'Voice input is not supported in this browser. Please use Google Chrome or Microsoft Edge.', hi: 'इस ब्राउज़र में आवाज़ इनपुट समर्थित नहीं है। कृपया Google Chrome या Microsoft Edge का उपयोग करें।', as: 'এই ব্ৰাউজাৰত ভইচ ইনপুট সমৰ্থিত নহয়। অনুগ্ৰহ কৰি Google Chrome বা Microsoft Edge ব্যৱহাৰ কৰক।' },

  /* ── Hospital locator (right bar) ── */
  hospital_sos_contact_label: { en: '👪 SOS Contact:', hi: '👪 SOS संपर्क:', as: '👪 SOS যোগাযোগ:' },
  hospital_help_locate: { en: '❗ Helps locate nearby hospitals & prepare SOS alerts', hi: '❗ आस-पास के अस्पताल खोजने और SOS अलर्ट तैयार करने में मदद करता है', as: '❗ ওচৰৰ চিকিৎসালয় বিচাৰিবলৈ আৰু SOS সতৰ্কতা প্ৰস্তুত কৰিবলৈ সহায় কৰে' },
  hospital_select_state: { en: 'Select State', hi: 'राज्य चुनें', as: 'ৰাজ্য বাছনি কৰক' },
  hospital_select_district: { en: 'Select District', hi: 'ज़िला चुनें', as: 'জিলা বাছনি কৰক' },
  hospital_select_area: { en: 'Select Area', hi: 'क्षेत्र चुनें', as: 'এলেকা বাছনি কৰক' },
  hospital_district_ph: { en: 'Enter district / city name', hi: 'ज़िला / शहर का नाम लिखें', as: 'জিলা / চহৰৰ নাম লিখক' },
  hospital_area_ph: { en: 'Optional: town, locality, or pincode', hi: 'वैकल्पिक: शहर, मोहल्ला या पिनकोड', as: 'ঐচ্ছিক: চহৰ, অঞ্চল বা পিনক’ড' },
  hospital_close_aria: { en: 'Close', hi: 'बंद करें', as: 'বন্ধ কৰক' },

  /* ── Auth modals ── */
  auth_or_email: { en: 'or sign in with email', hi: 'या ईमेल से लॉगिन करें', as: 'নাইবা ইমেইলৰে লগইন কৰক' },
  auth_logging_in: { en: 'Logging in...', hi: 'लॉगिन हो रहा है...', as: 'লগইন হৈছে...' },
  auth_patient_registration: { en: 'Patient Registration', hi: 'मरीज़ पंजीकरण', as: 'ৰোগী পঞ্জীয়ন' },
  auth_create_account: { en: 'Create your account', hi: 'अपना अकाउंट बनाएं', as: 'আপোনাৰ একাউণ্ট বনাওক' },
  auth_or_register_email: { en: 'or register with email', hi: 'या ईमेल से पंजीकरण करें', as: 'নাইবা ইমেইলৰে পঞ্জীয়ন কৰক' },
  auth_full_name: { en: 'Full Name', hi: 'पूरा नाम', as: 'পূৰ্ণ নাম' },
  auth_full_name_star: { en: 'Full Name *', hi: 'पूरा नाम *', as: 'পূৰ্ণ নাম *' },
  auth_age: { en: 'Age', hi: 'आयु', as: 'বয়স' },
  auth_register: { en: 'Register', hi: 'पंजीकरण करें', as: 'পঞ্জীয়ন কৰক' },
  auth_login_here: { en: 'Login here', hi: 'यहाँ लॉगिन करें', as: 'ইয়াত লগইন কৰক' },
  auth_processing: { en: 'Processing...', hi: 'प्रसंस्करण हो रहा है...', as: 'প্ৰক্ৰিয়াকৰণ হৈছে...' },
  auth_processing_2: { en: '⏳ Processing...', hi: '⏳ प्रसंस्करण हो रहा है...', as: '⏳ প্ৰক্ৰিয়াকৰণ হৈছে...' },
  auth_already_account: { en: 'Already have an account?', hi: 'क्या आपका पहले से अकाउंट है?', as: 'আপোনাৰ ইতিমধ্যে একাউণ্ট আছে নেকি?' },
  auth_already_registered: { en: 'Already registered?', hi: 'क्या आप पहले से पंजीकृत हैं?', as: 'ইতিমধ্যে পঞ্জীয়ন হৈছে নেকি?' },
  auth_reset_subtitle: { en: 'Enter your email to receive a password reset link', hi: 'पासवर्ड रीसेट लिंक पाने के लिए अपना ईमेल लिखें', as: 'পাছৱৰ্ড ৰিছেট লিংক পাবলৈ ইমেইল লিখক' },
  auth_reset_desc: { en: "Enter your email address and we'll send you a secure link to reset your password.", hi: 'अपना ईमेल लिखें, हम पासवर्ड रीसेट के लिए सुरक्षित लिंक भेजेंगे।', as: 'আপোনাৰ ইমেইল লিখক, আমি পাছৱৰ্ড ৰিছেটৰ বাবে সুৰক্ষিত লিংক পঠাম।' },
  auth_send_reset: { en: 'Send Reset Link', hi: 'रीसेट लिंक भेजें', as: 'ৰিছেট লিংক পঠাওক' },
  auth_sending: { en: 'Sending...', hi: 'भेजा जा रहा है...', as: 'পঠিওৱা হৈছে...' },
  auth_back_login: { en: 'Back to Login', hi: 'लॉगिन पर वापस जाएं', as: 'লগইনলৈ ঘূৰি যাওক' },
  auth_reset_password_btn: { en: 'Reset Password', hi: 'पासवर्ड रीसेट करें', as: 'পাছৱৰ্ড ৰিছেট কৰক' },
  auth_forgot_red: { en: '🔴 Forgot Password?', hi: '🔴 पासवर्ड भूल गए?', as: '🔴 পাছৱৰ্ড পাহৰিলে?' },
  auth_doctor_reg: { en: '🪪 Doctor Registration', hi: '🪪 डॉक्टर पंजीकरण', as: '🪪 চিকিৎসক পঞ্জীয়ন' },
  auth_doctor_reg_sub: { en: 'Join our network of healthcare professionals', hi: 'स्वास्थ्य पेशेवरों के हमारे नेटवर्क से जुड़ें', as: 'স্বাস্থ্য পেছাদাৰীসকলৰ আমাৰ নেটৱৰ্কত যোগ দিয়ক' },
  auth_specialty_star: { en: 'Specialty *', hi: 'विशेषज्ञता *', as: 'বিশেষজ্ঞতা *' },
  auth_select_specialty: { en: 'Select Specialty', hi: 'विशेषज्ञता चुनें', as: 'বিশেষজ্ঞতা বাছনি কৰক' },
  auth_phone_star: { en: 'Phone Number *', hi: 'फ़ोन नंबर *', as: 'ফোন নম্বৰ *' },
  auth_license_star: { en: 'Medical License Number *', hi: 'चिकित्सा लाइसेंस नंबर *', as: 'চিকিৎসা অনুজ্ঞাপত্ৰ নম্বৰ *' },
  auth_doctor_login: { en: '🪪 Doctor Login', hi: '🪪 डॉक्टर लॉगिन', as: '🪪 চিকিৎসক লগইন' },
  auth_doctor_login_sub: { en: 'Access your professional dashboard', hi: 'अपना पेशेवर डैशबोर्ड देखें', as: 'আপোনাৰ পেছাদাৰী ডেশ্বব’ৰ্ড চাওক' },
  auth_logging_in_2: { en: '⏳ Logging in...', hi: '⏳ लॉगिन हो रहा है...', as: '⏳ লগইন হৈছে...' },
  auth_email_star: { en: 'Email *', hi: 'ईमेल *', as: 'ইমেইল *' },
  auth_password_star: { en: 'Password *', hi: 'पासवर्ड *', as: 'পাছৱৰ্ড *' },
  auth_password_ph: { en: 'Enter your password', hi: 'अपना पासवर्ड लिखें', as: 'আপোনাৰ পাছৱৰ্ড লিখক' },
  auth_password_min_ph: { en: 'Minimum 6 characters', hi: 'कम से कम 6 अक्षर', as: 'কমেও 6 আখৰ' },
  auth_consent_prototype: { en: 'I understand NEUROBUDDYY.AI is an educational prototype (not medical diagnosis or emergency dispatch) and consent to storing my profile and assessment data in Firebase.', hi: 'मैं समझता/समझती हूँ कि NEUROBUDDYY.AI एक शैक्षणिक प्रोटोटाइप है (चिकित्सा निदान या आपातकालीन डिस्पैच नहीं) और मैं Firebase में अपनी प्रोफ़ाइल और आकलन डेटा सहेजने की सहमति देता/देती हूँ।', as: 'মই বুজি পাইছো যে NEUROBUDDYY.AI এটা শিক্ষামূলক প্ৰ’ট’টাইপ (চিকিৎসা নিৰ্ণয় বা জৰুৰীকালীন ডিছপেচ নহয়) আৰু মই Firebase-ত মোৰ প্ৰফাইল আৰু মূল্যায়ন ডেটা সংৰক্ষণ কৰিবলৈ সন্মতি দিছো।' },
  auth_consent_doctor: { en: 'I understand clinician accounts without admin verification are displayed as Demo / Test Clinicians and consent to storing my directory profile in Firebase.', hi: 'मैं समझता/समझती हूँ कि बिना एडमिन सत्यापन वाले क्लीनिशियन अकाउंट Demo / Test Clinician के रूप में दिखेंगे और मैं Firebase में अपनी निर्देशिका प्रोफ़ाइल सहेजने की सहमति देता/देती हूँ।', as: 'মই বুজি পাইছো যে প্ৰশাসনিক যাচাই নথকা চিকিৎসক একাউণ্ট Demo / Test Clinician হিচাপে দেখুওৱা হ’ব আৰু মই Firebase-ত মোৰ ডাইৰেক্টৰী প্ৰফাইল সংৰক্ষণ কৰিবলৈ সন্মতি দিছো।' },
  auth_name_ph: { en: 'John Doe', hi: 'आपका नाम लिखें', as: 'আপোনাৰ নাম লিখক' },
  auth_doctor_name_ph: { en: 'Dr. John Doe', hi: 'डॉ. आपका नाम', as: 'ডা. আপোনাৰ নাম' },
  auth_phone_ph: { en: '+91-XXXXXXXXXX', hi: '+91-XXXXXXXXXX नंबर लिखें', as: '+91-XXXXXXXXXX নম্বৰ লিখক' },
  auth_license_ph: { en: 'Registration Reference (Demo/Test Accounts Allowed)', hi: 'पंजीकरण संदर्भ (डेमो/टेस्ट अकाउंट चलेगा)', as: 'পঞ্জীয়ন উল্লেখ (ডেমো/টেষ্ট একাউণ্ট চলিব)' },
  spec_general_physician: { en: 'General Physician', hi: 'सामान्य चिकित्सक', as: 'সাধাৰণ চিকিৎসক' },
  spec_neurologist: { en: 'Neurologist', hi: 'न्यूरोलॉजिस्ट', as: 'স্নায়ু বিশেষজ্ঞ' },
  spec_psychiatrist: { en: 'Psychiatrist', hi: 'मनोचिकित्सक', as: 'মানসিক চিকিৎসক' },
  spec_neurosurgeon: { en: 'Neurosurgeon', hi: 'न्यूरोसर्जन', as: 'স্নায়ু শল্য চিকিৎসক' },
  spec_neurophysiologist: { en: 'Neurophysiologist', hi: 'न्यूरोफ़िज़ियोलॉजिस्ट', as: 'স্নায়ু শৰীৰতত্ববিদ' },
  spec_neuroradiologist: { en: 'Neuroradiologist', hi: 'न्यूरोरेडियोलॉजिस्ट', as: 'স্নায়ু ৰেডিঅ’লজিষ্ট' },

  /* ── Profile / account ── */
  profile_personal: { en: 'Personal Information', hi: 'व्यक्तिगत जानकारी', as: 'ব্যক্তিগত তথ্য' },
  profile_save: { en: 'Save', hi: 'सहेजें', as: 'সংৰক্ষণ কৰক' },
  profile_gender: { en: 'Gender', hi: 'लिंग', as: 'লিংগ' },
  profile_not_specified: { en: 'Not specified', hi: 'निर्दिष्ट नहीं', as: 'নিৰ্ধাৰণ কৰা নাই' },
  profile_male: { en: 'Male', hi: 'पुरुष', as: 'পুৰুষ' },
  profile_female: { en: 'Female', hi: 'महिला', as: 'মহিলা' },
  profile_other: { en: 'Other', hi: 'अन्य', as: 'অন্য' },
  profile_prefer_not_say: { en: 'Prefer not to say', hi: 'बताना नहीं चाहते', as: 'ক’ব নিবিচাৰো' },
  profile_sos_name: { en: 'SOS Contact Name', hi: 'SOS संपर्क नाम', as: 'SOS যোগাযোগৰ নাম' },
  profile_sos_phone: { en: 'SOS Contact Phone', hi: 'SOS संपर्क फ़ोन', as: 'SOS যোগাযোগৰ ফোন' },
  profile_sos_name_ph: { en: 'Family / caregiver name', hi: 'परिवार / देखभालकर्ता का नाम', as: 'পৰিয়াল / যত্নদাতাৰ নাম' },
  profile_sos_phone_ph: { en: '+91 98XXXXXXXX', hi: '+91 98XXXXXXXX नंबर', as: '+91 98XXXXXXXX নম্বৰ' },
  profile_account_details: { en: 'Account Details', hi: 'अकाउंट विवरण', as: 'একাউণ্টৰ বিৱৰণ' },
  profile_email_address: { en: 'Email Address', hi: 'ईमेल पता', as: 'ইমেইল ঠিকনা' },
  profile_patient_id: { en: 'Patient ID', hi: 'मरीज़ ID', as: 'ৰোগী ID' },
  profile_member_since: { en: 'Member Since', hi: 'सदस्यता से', as: 'সদস্য হৈছে' },
  profile_health_stats: { en: 'Health Statistics', hi: 'स्वास्थ्य आँकड़े', as: 'স্বাস্থ্যৰ পৰিসংখ্যা' },
  profile_consultations: { en: 'Consultations', hi: 'परामर्श', as: 'পৰামৰ্শ' },
  profile_neuroscores_taken: { en: 'NeuroScores Taken', hi: 'किए गए न्यूरोस्कोर', as: 'কৰা নিউৰোস্কৰ' },
  profile_doctor_id: { en: '🆔 Doctor ID (Unique)', hi: '🆔 डॉक्टर ID (अद्वितीय)', as: '🆔 চিকিৎসক ID (অনন্য)' },
  profile_phone_number: { en: '📱 Phone Number', hi: '📱 फ़ोन नंबर', as: '📱 ফোন নম্বৰ' },
  profile_specialty_editable: { en: '🩺 Specialty (Editable)', hi: '🩺 विशेषज्ञता (बदल सकते हैं)', as: '🩺 বিশেষজ্ঞতা (সলনি কৰিব পাৰে)' },
  profile_current_status: { en: '🟢 Current Status', hi: '🟢 वर्तमान स्थिति', as: '🟢 বৰ্তমান অৱস্থা' },
  status_available: { en: '✅ Available', hi: '✅ उपलब्ध', as: '✅ উপলব্ধ' },
  status_busy: { en: '🔴 Busy / Engaged', hi: '🔴 व्यस्त', as: '🔴 ব্যস্ত' },
  status_offline: { en: '⚫ Offline', hi: '⚫ ऑफ़लाइन', as: '⚫ অফলাইন' },
  status_available_short: { en: '🟢Available', hi: '🟢उपलब्ध', as: '🟢উপলব্ধ' },
  status_engaged_short: { en: '🔴 Engaged', hi: '🔴 व्यस्त', as: '🔴 ব্যস্ত' },
  profile_export: { en: '⬇️ Export My Data (JSON)', hi: '⬇️ मेरा डेटा निर्यात करें (JSON)', as: '⬇️ মোৰ ডেটা ৰপ্তানি কৰক (JSON)' },
  profile_delete_account: { en: '🗑️ Delete My Account & Data', hi: '🗑️ मेरा अकाउंट और डेटा हटाएं', as: '🗑️ মোৰ একাউণ্ট আৰু ডেটা মচক' },
  not_set: { en: 'Not set', hi: 'सेट नहीं है', as: 'ঠিক কৰা নাই' },
  not_linked: { en: 'Not Linked', hi: 'लिंक नहीं है', as: 'লিংক কৰা নাই' },
  edit_btn: { en: 'Edit', hi: 'संपादित करें', as: 'সম্পাদনা কৰক' },
  logout_btn: { en: '🚪 Logout', hi: '🚪 लॉगआउट', as: '🚪 লগআউট' },
  contact_name_ph2: { en: 'Contact name', hi: 'संपर्क नाम', as: 'যোগাযোগৰ নাম' },
  contact_phone_ph2: { en: '+91 phone number', hi: '+91 फ़ोन नंबर', as: '+91 ফোন নম্বৰ' },
  your_status: { en: 'Your Status:', hi: 'आपकी स्थिति:', as: 'আপোনাৰ অৱস্থা:' },
  doctor_dashboard: { en: '👨‍⚕️Doctor Dashboard', hi: '👨‍⚕️डॉक्टर डैशबोर्ड', as: '👨‍⚕️চিকিৎসক ডেশ্বব’ৰ্ড' },
  sync_link_watch: { en: 'Sync / Link Watch', hi: 'घड़ी सिंक / लिंक करें', as: 'ঘড়ী ছিংক / লিংক কৰক' },

  /* ── Teleconsult call UI ── */
  call_incoming: { en: '📞 Incoming Call', hi: '📞 आने वाली कॉल', as: '📞 অহা কল' },
  call_clinician: { en: 'Clinician', hi: 'चिकित्सक', as: 'চিকিৎসক' },
  call_voice: { en: 'Voice Call', hi: 'आवाज़ कॉल', as: 'ভইচ কল' },
  call_decline: { en: '❗ Decline', hi: '❗ अस्वीकार करें', as: '❗ নাকচ কৰক' },
  call_accept: { en: '✅ Accept', hi: '✅ स्वीकार करें', as: '✅ গ্ৰহণ কৰক' },
  call_active: { en: 'Active Call', hi: 'सक्रिय कॉल', as: 'সক্ৰিয় কল' },
  call_hd_video: { en: 'HD Video', hi: 'HD वीडियो', as: 'HD ভিডিঅ’' },
  call_live: { en: '🟢 LIVE', hi: '🟢 लाइव', as: '🟢 লাইভ' },
  call_weak_network: { en: '⚠️ Weak mobile network detected — switched to Audio-Only Mode to keep voice crystal clear', hi: '⚠️ कमज़ोर मोबाइल नेटवर्क मिला — आवाज़ स्पष्ट रखने के लिए ऑडियो-ओनली मोड चालू किया', as: '⚠️ দুৰ্বল ম’বাইল নেটৱৰ্ক ধৰা পৰিছে — ভইচ স্পষ্ট ৰাখিবলৈ অডিঅ’-অনলি মোড চালু কৰা হৈছে' },
  call_restore_video: { en: 'Restore Video', hi: 'वीडियो फिर चालू करें', as: 'ভিডিঅ’ পুনৰ চালু কৰক' },
  call_patient_brief: { en: '📋 Patient Clinical Brief (Pre-Call Summary)', hi: '📋 मरीज़ का नैदानिक सारांश (कॉल से पहले)', as: '📋 ৰোগীৰ চিকিৎসা সাৰাংশ (কলৰ আগতে)' },
  call_audio: { en: 'Audio Call', hi: 'ऑडियो कॉल', as: 'অডিঅ’ কল' },
  call_audio_only_low: { en: '📶 Audio-Only (Low Data)', hi: '📶 ऑडियो-ओनली (कम डेटा)', as: '📶 অডিঅ’-অনলি (কম ডেটা)' },
  call_mute_aria: { en: 'Mute Microphone', hi: 'माइक बंद करें', as: 'মাইক বন্ধ কৰক' },
  call_camera_off_aria: { en: 'Turn Camera Off', hi: 'कैमरा बंद करें', as: 'কেমেৰা বন্ধ কৰক' },
  call_audio_only_aria: { en: 'Toggle Audio-Only Mode (Low Data)', hi: 'ऑडियो-ओनली मोड बदलें (कम डेटा)', as: 'অডিঅ’-অনলি মোড সলনি কৰক (কম ডেটা)' },
  call_video_aria: { en: 'Video Call', hi: 'वीडियो कॉल', as: 'ভিডিঅ’ কল' },
  call_voice_aria: { en: 'Voice Call', hi: 'आवाज़ कॉल', as: 'ভইচ কল' },
  call_general_safety: { en: 'General safety advice', hi: 'सामान्य सुरक्षा सलाह', as: 'সাধাৰণ সুৰক্ষা পৰামৰ্শ' },

  /* ── Emergency SOS & dispatch ── */
  sos_title: { en: 'Emergency SOS & Dispatch', hi: 'आपातकालीन SOS और डिस्पैच', as: 'জৰুৰীকালীন SOS আৰু ডিছপেচ' },
  sos_dial_108_instant: { en: '📞 Dial 108 Now (Instant / Offline)', hi: '📞 108 पर अभी कॉल करें (तुरंत / ऑफ़लाइन)', as: '📞 এতিয়া 108-ত কল কৰক (তৎক্ষণাৎ / অফলাইন)' },
  sos_prep_question: { en: 'Need automated SOS prep? Configure or verify your registered family contact below, then tap', hi: 'स्वचालित SOS तैयारी चाहिए? नीचे अपना पंजीकृत परिवार संपर्क सेट या जांच करें, फिर टैप करें', as: 'স্বয়ংক্ৰিয় SOS প্ৰস্তুতি লাগে নেকি? তলত আপোনাৰ পঞ্জীকৃত পৰিয়ালৰ যোগাযোগ ঠিক কৰি যাচাই কৰক, তাৰ পিছত টেপ কৰক' },
  sos_registered_contact: { en: '👪 Registered Emergency Contact', hi: '👪 पंजीकृत आपातकालीन संपर्क', as: '👪 পঞ্জীকৃত জৰুৰীকালীন যোগাযোগ' },
  sos_notice_title: { en: '⚠️ Important Dispatch Notice:', hi: '⚠️ महत्वपूर्ण डिस्पैच सूचना:', as: '⚠️ গুৰুত্বপূৰ্ণ ডিছপেচ জাননী:' },
  sos_prefills_sms: { en: 'Pre-fills an instant SMS alert for your registered emergency contact', hi: 'आपके पंजीकृत आपातकालीन संपर्क के लिए तुरंत SMS अलर्ट तैयार करता है', as: 'আপোনাৰ পঞ্জীকৃত জৰুৰীকালীন যোগাযোগৰ বাবে তৎক্ষণাৎ SMS সতৰ্কতা প্ৰস্তুত কৰে' },
  sos_logs_hospital: { en: 'Logs your selected hospital reference and emergency location', hi: 'आपके चुने अस्पताल का संदर्भ और आपातकालीन स्थान दर्ज करता है', as: 'আপুনি বাছনি কৰা চিকিৎসালয়ৰ উল্লেখ আৰু জৰুৰী অৱস্থান লিপিবদ্ধ কৰে' },
  sos_future_milestone: { en: 'Direct national 108 dispatch is a future milestone pending official authorization — always use', hi: 'सीधा राष्ट्रीय 108 डिस्पैच आधिकारिक अनुमति के बाद की योजना है — हमेशा उपयोग करें', as: 'প্ৰত্যক্ষ ৰাষ্ট্ৰীয় 108 ডিছপেচ আনুষ্ঠানিক অনুমতিৰ পিছৰ পদক্ষেপ — সদায় ব্যৱহাৰ কৰক' },
  sos_dial_108_now: { en: 'Dial 108 Now', hi: '108 पर कॉल करें', as: '108-ত কল কৰক' },
  sos_for_immediate: { en: 'for immediate ambulance dispatch', hi: 'तुरंत एम्बुलेंस डिस्पैच के लिए', as: 'তৎক্ষণাৎ এম্বুলেন্স ডিছপেচৰ বাবে' },
  sos_cancel_mistake: { en: 'Click "Cancel" if this was a mistake', hi: 'यदि यह ग़लती थी तो "Cancel" पर क्लिक करें', as: 'ভুল হ’লে "Cancel"-ত ক্লিক কৰক' },
  sos_send_alert: { en: '🚨 Send SOS Alert', hi: '🚨 SOS अलर्ट भेजें', as: '🚨 SOS সতৰ্কতা পঠাওক' },
  sos_preparing: { en: 'Preparing Emergency SOS...', hi: 'आपातकालीन SOS तैयार हो रहा है...', as: 'জৰুৰীকালীন SOS প্ৰস্তুত হৈছে...' },
  sos_preparing_desc: { en: 'Logging SOS alert and generating your emergency contact SMS & 108 links.', hi: 'SOS अलर्ट दर्ज हो रहा है और आपके आपातकालीन संपर्क SMS व 108 लिंक बन रहे हैं।', as: 'SOS সতৰ্কতা লিপিবদ্ধ হৈছে আৰু আপোনাৰ জৰুৰীকালীন যোগাযোগ SMS আৰু 108 লিংক প্ৰস্তুত হৈছে।' },
  sos_alert_prepared: { en: 'SOS Alert Prepared!', hi: 'SOS अलर्ट तैयार है!', as: 'SOS সতৰ্কতা প্ৰস্তুত!' },
  sos_call_108_amb_now: { en: '📞 Call 108 Ambulance Now', hi: '📞 108 एम्बुलेंस पर अभी कॉल करें', as: '📞 এতিয়া 108 এম্বুলেন্সত কল কৰক' },
  sos_use_direct: { en: 'Use Direct 108 / SMS', hi: 'सीधा 108 / SMS उपयोग करें', as: 'প্ৰত্যক্ষ 108 / SMS ব্যৱহাৰ কৰক' },
  sos_direct_actions: { en: 'Direct Emergency Actions', hi: 'सीधी आपातकालीन कार्रवाइयाँ', as: 'প্ৰত্যক্ষ জৰুৰীকালীন ব্যৱস্থা' },
  sos_unable_backend: { en: 'Unable to reach backend logger right now. Dial ambulance services directly:', hi: 'बैकएंड लॉगर तक अभी नहीं पहुँच पा रहे। सीधे एम्बुलेंस सेवा पर कॉल करें:', as: 'বেকএণ্ড লগাৰলৈ এতিয়া সংযোগ হোৱা নাই। প্ৰত্যক্ষভাৱে এম্বুলেন্স সেৱাত কল কৰক:' },
  sos_call_108_immediately: { en: '📞 Call 108 Immediately', hi: '📞 तुरंत 108 पर कॉल करें', as: '📞 তৎক্ষণাৎ 108-ত কল কৰক' },
  sos_trigger_confirm: { en: 'Trigger SOS alert (or cancel to dial 108 directly)?', hi: 'SOS अलर्ट भेजें (या रद्द करके सीधे 108 पर कॉल करें)?', as: 'SOS সতৰ্কতা পঠাম নে (নাইবা বাতিল কৰি প্ৰত্যক্ষ 108-ত কল কৰিম)?' },
  sos_cancelled: { en: 'Cancelled', hi: 'रद्द किया गया', as: 'বাতিল হ’ল' },
  sos_not_sent: { en: 'Emergency alert was not sent.', hi: 'आपातकालीन अलर्ट नहीं भेजा गया।', as: 'জৰুৰীকালীন সতৰ্কতা পঠোৱা নগ’ল।' },
  sos_offline_title: { en: 'You Are Offline', hi: 'आप ऑफ़लाइन हैं', as: 'আপুনি অফলাইন' },
  sos_offline_sub: { en: 'Internet connection lost — SMS fallback activated', hi: 'इंटरनेट कनेक्शन टूटा — SMS विकल्प चालू है', as: 'ইণ্টাৰনেট সংযোগ বিচ্ছিন্ন — SMS বিকল্প চালু হৈছে' },
  sos_send_sms_to: { en: '📱 Send Emergency SMS to', hi: '📱 आपातकालीन SMS भेजें', as: '📱 জৰুৰীকালীন SMS পঠাওক' },
  sos_call_108_national: { en: '📞 Call 108 (National Emergency)', hi: '📞 108 पर कॉल करें (राष्ट्रीय आपातकाल)', as: '📞 108-ত কল কৰক (ৰাষ্ট্ৰীয় জৰুৰীকাল)' },
  sos_will_prepare_sms: { en: 'Will prepare SMS for', hi: 'SMS तैयार होगा', as: 'SMS প্ৰস্তুত হ’ব' },
  sos_no_family_phone: { en: 'No family phone saved yet — enter one below or dial 108 above.', hi: 'अभी कोई परिवार फ़ोन सहेजा नहीं है — नीचे लिखें या ऊपर 108 पर कॉल करें।', as: 'এতিয়াও কোনো পৰিয়ালৰ ফোন সংৰক্ষণ কৰা নাই — তলত লিখক নাইবা ওপৰত 108-ত কল কৰক।' },
  sos_no_location_yet: { en: 'No hospital location or family SOS phone is saved yet. For immediate emergency help:', hi: 'अभी कोई अस्पताल स्थान या परिवार SOS फ़ोन सहेजा नहीं है। तुरंत मदद के लिए:', as: 'এতিয়াও কোনো চিকিৎসালয়ৰ অৱস্থান বা পৰিয়াল SOS ফোন সংৰক্ষণ কৰা নাই। তৎক্ষণাৎ সহায়ৰ বাবে:' },
  sos_set_sidebar: { en: 'Or set your district & family contact in the right sidebar.', hi: 'या दाएं साइडबार में अपना ज़िला और परिवार संपर्क सेट करें।', as: 'নাইবা সোঁ পাৰ্শ্ববাৰ্টত আপোনাৰ জিলা আৰু পৰিয়ালৰ যোগাযোগ ঠিক কৰক।' },
  sos_sms_body_prefix: { en: '🚨 NEUROLOGICAL EMERGENCY! Patient needs IMMEDIATE help at:', hi: '🚨 तंत्रिका आपातकाल! मरीज़ को तुरंत मदद चाहिए:', as: '🚨 স্নায়ু জৰুৰী অৱস্থা! ৰোগীক তৎক্ষণাৎ সহায় লাগে:' },
  sos_follow_steps: { en: 'Follow these 3 quick steps in', hi: 'इन 3 आसान चरणों का पालन करें', as: 'এই 3 সহজ পদক্ষেপ অনুসৰণ কৰক' },
  demo_no_real_notice: { en: 'This platform is running in safe demonstration mode. No real ambulance, hospital, SMS, or email was contacted. If this is a real medical emergency, please dial 108 manually on your phone.', hi: 'यह प्लेटफ़ॉर्म सुरक्षित डेमो मोड में है। कोई असली एम्बुलेंस, अस्पताल, SMS या ईमेल संपर्क नहीं किया गया। यदि यह असली चिकित्सा आपातकाल है, तो कृपया अपने फ़ोन से स्वयं 108 डायल करें।', as: 'এই প্লেটফৰ্ম সুৰক্ষিত ডেমো মোডত আছে। কোনো প্ৰকৃত এম্বুলেন্স, চিকিৎসালয়, SMS বা ইমেইলত যোগাযোগ কৰা নাই। যদি এইটো প্ৰকৃত চিকিৎসা জৰুৰী অৱস্থা, অনুগ্ৰহ কৰি নিজৰ ফোনৰ পৰা 108 ডায়েল কৰক।' },
  demo_banner: { en: 'DEMO SIMULATION — NO REAL CALL OR OFFICIAL ALERT SENT', hi: 'डेमो सिम्युलेशन — कोई असली कॉल या आधिकारिक अलर्ट नहीं भेजा गया', as: 'ডেমো ছিমুলেশ্যন — কোনো প্ৰকৃত কল বা আনুষ্ঠানিক সতৰ্কতা পঠোৱা নগ’ল' },
  demo_end_close: { en: 'End Simulation / Close', hi: 'सिम्युलेशन समाप्त / बंद करें', as: 'ছিমুলেশ্যন শেষ / বন্ধ কৰক' },
  demo_sim_sms_preview: { en: 'Simulating Emergency SMS Preview', hi: 'आपातकालीन SMS पूर्वावलोकन का सिम्युलेशन', as: 'জৰুৰীকালীন SMS পূৰ্বাৱলোকনৰ ছিমুলেশ্যন' },
  demo_sim_call: { en: 'Simulating Emergency Call', hi: 'आपातकालीन कॉल का सिम्युलेशन', as: 'জৰুৰীকালীন কলৰ ছিমুলেশ্যন' },
  demo_hospital_preview: { en: 'Hospital Dispatch Preview Ready', hi: 'अस्पताल डिस्पैच पूर्वावलोकन तैयार', as: 'চিকিৎসালয় ডিছপেচ পূৰ্বাৱলোকন সাজু' },
  demo_family_preview: { en: 'Family Alert Preview Ready', hi: 'परिवार अलर्ट पूर्वावलोकन तैयार', as: 'পৰিয়াল সতৰ্কতা পূৰ্বাৱলোকন সাজু' },
  critical_emergency_countdown: { en: 'CRITICAL EMERGENCY', hi: 'गंभीर आपातकाल', as: 'সংকটজনক জৰুৰী অৱস্থা' },
  countdown_seconds: { en: 'SECONDS', hi: 'सेकंड', as: 'ছেকেণ্ড' },
  countdown_sim_text: { en: 'Simulated emergency dispatch popup will open when timer reaches 0.', hi: 'टाइमर 0 पर पहुँचने पर सिम्युलेटेड आपातकालीन डिस्पैच पॉपअप खुलेगा।', as: 'টাইমাৰ 0 হ’লে ছিমুলেটেড জৰুৰীকালীন ডিছপেচ পপআপ খুলিব।' },
  countdown_cancel_now: { en: 'Press CANCEL immediately if this is a false alarm.', hi: 'यदि यह झूठा अलार्म है तो तुरंत CANCEL दबाएं।', as: 'মিছা সতৰ্কতা হ’লে তৎক্ষণাৎ CANCEL টিপক।' },
  countdown_cancel_btn: { en: '✋ CANCEL', hi: '✋ रद्द करें', as: '✋ বাতিল কৰক' },
  countdown_call_108_now: { en: '📞 Call 108 NOW', hi: '📞 अभी 108 पर कॉल करें', as: '📞 এতিয়া 108-ত কল কৰক' },
  critical_vitals_alerting: { en: '🚨 Critical vitals detected — Alerting family in', hi: '🚨 गंभीर वाइटल मिले — परिवार को अलर्ट किया जा रहा है', as: '🚨 সংকটজনক ভাইটেল ধৰা পৰিছে — পৰিয়ালক সতৰ্ক কৰা হৈছে' },

  /* ── Symptoms Gallery chrome (mirrors symptoms_gallery.js UI_I18N) ── */
  symptoms_panel_title: { en: 'Symptoms & Clinical Guide', hi: 'लक्षण और क्लिनिकल गाइड', as: 'লক্ষণ আৰু ক্লিনিকেল গাইড' },
  symptoms_panel_subtitle: { en: 'Tap any symptom for red flags, first steps, or instant triage', hi: 'ख़तरे के संकेत, प्राथमिक कदम या तुरंत जांच के लिए कोई लक्षण चुनें', as: 'বিপদৰ সংকেত, প্ৰাথমিক পদক্ষেপ বা তৎক্ষণাৎ পৰীক্ষাৰ বাবে যিকোনো লক্ষণত টেপ কৰক' },
  symptoms_upload_btn: { en: 'Upload Medical Report / Rx (Client-Side OCR)', hi: 'मेडिकल रिपोर्ट / पर्चा अपलोड करें (सुरक्षित OCR)', as: 'মেডিকেল ৰিপ’ৰ্ট / প্ৰেছক্ৰিপচন আপল’ড কৰক (OCR)' },
  symptoms_search_ph: { en: 'Filter symptoms...', hi: 'लक्षण खोजें...', as: 'লক্ষণ বিচাৰক...' },
  symptoms_clear_search: { en: 'Clear search', hi: 'खोज साफ़ करें', as: 'সন্ধান মচক' },
  symptoms_empty: { en: 'No symptoms match your filter. Try another keyword or tap "All".', hi: 'कोई लक्षण नहीं मिला। कृपया दूसरा शब्द खोजें या "सभी" चुनें।', as: 'কোনো লক্ষণ পোৱা নগ’ল। অনুগ্ৰহ কৰি বেলেগ শব্দ দিয়ক বা "সকলো" টেপ কৰক।' },
  sev_mild: { en: 'Mild', hi: 'सामान्य', as: 'সাধাৰণ' },
  sev_consult_doctor: { en: 'Consult Doctor', hi: 'डॉक्टर से मिलें', as: 'ডাক্তৰক দেখুৱাওক' },
  sev_emergency: { en: 'Emergency', hi: 'आपातकाल (108)', as: 'জৰুৰীকালীন (108)' },
  cat_all: { en: 'All', hi: 'सभी', as: 'সকলো' },
  cat_emergency: { en: 'Emergency', hi: 'आपातकाल', as: 'জৰুৰীকালীন' },
  cat_neurology: { en: 'Neurology', hi: 'न्यूरोलॉजी', as: 'স্নায়ু আৰু মগজু' },
  cat_fever: { en: 'Fever', hi: 'बुखार व संक्रमण', as: 'জ্বৰ আৰু সংক্ৰমণ' },
  cat_spine: { en: 'Spine & Nerves', hi: 'रीढ़ व नसें', as: 'মেৰুদণ্ড আৰু স্নায়ু' },
  cat_general: { en: 'General', hi: 'सामान्य स्वास्थ्य', as: 'সাধাৰণ স্বাস্থ্য' },
  sym_feels_like: { en: 'What it feels like', hi: 'यह कैसा महसूस होता है', as: 'কেনে অনুভৱ হয়' },
  sym_common_causes: { en: 'Common causes', hi: 'सामान्य कारण', as: 'সাধাৰণ কাৰণসমূহ' },
  sym_red_flags: { en: 'Red flags (Act fast if...)', hi: 'ख़तरे के संकेत (तुरंत ध्यान दें)', as: 'বিপদৰ সংকেত (লগে লগে সাৱধান হওক)' },
  sym_first_steps: { en: 'Safe immediate steps', hi: 'सुरक्षित प्राथमिक कदम', as: 'নিৰাপদ প্ৰাথমিক পদক্ষেপ' },
  sym_ask_ai: { en: 'Ask AI', hi: 'AI से पूछें', as: 'AI-ক সোধক' },
  sym_guided_check: { en: 'Guided Check', hi: 'गाइडेड जांच', as: 'গাইডেড পৰীক্ষা' },
  sym_close_aria: { en: 'Close gallery', hi: 'गैलरी बंद करें', as: 'গেলেৰী বন্ধ কৰক' },
  sym_gallery_aria: { en: 'Symptoms Gallery', hi: 'लक्षण गैलरी', as: 'লক্ষণ গেলেৰী' },

  /* ── OCR report reader ── */
  ocr_title: { en: '🔬 Medical Report & Rx Reader', hi: '🔬 मेडिकल रिपोर्ट और पर्चा रीडर', as: '🔬 মেডিকেল ৰিপ’ৰ্ট আৰু প্ৰেছক্ৰিপচন ৰিডাৰ' },
  ocr_subtitle: { en: '100% private — scanned on your device (0 server uploads)', hi: '100% निजी — आपके डिवाइस पर स्कैन (0 सर्वर अपलोड)', as: '100% ব্যক্তিগত — আপোনাৰ ডিভাইচত স্কেন (0 ছাৰ্ভাৰ আপল’ড)' },
  ocr_preprocessing: { en: 'Preprocessing image…', hi: 'तस्वीर तैयार हो रही है…', as: 'ছবি প্ৰস্তুত হৈছে…' },
  ocr_extracted_label: { en: '📄 Verified Extracted Text (you can edit typos):', hi: '📄 निकाला गया पाठ (ग़लतियाँ सुधार सकते हैं):', as: '📄 উলিওৱা লিখনি (ভুল শুধৰাব পাৰে):' },
  ocr_ask_ai_explain: { en: '🧠 Ask NEUROBUDDYY AI to Explain', hi: '🧠 NEUROBUDDYY AI से समझाएं', as: '🧠 NEUROBUDDYY AI-ক বুজাবলৈ কওক' },
  ocr_upload_another: { en: '📎 Upload Another Image', hi: '📎 दूसरी तस्वीर अपलोड करें', as: '📎 আন এখন ছবি আপল’ড কৰক' },
  ocr_upload_hint_title: { en: 'Upload clear photo/screenshot of report (JPG/PNG)', hi: 'रिपोर्ट की साफ़ तस्वीर/स्क्रीनशॉट अपलोड करें (JPG/PNG)', as: 'ৰিপ’ৰ্টৰ স্পষ্ট ফটো/স্ক্ৰীণশ্বট আপল’ড কৰক (JPG/PNG)' },
  ocr_upload_aria: { en: 'Upload report image', hi: 'रिपोर्ट तस्वीर अपलोड करें', as: 'ৰিপ’ৰ্টৰ ছবি আপল’ড কৰক' },
  ocr_close_aria: { en: 'Close report reader', hi: 'रिपोर्ट रीडर बंद करें', as: 'ৰিপ’ৰ্ট ৰিডাৰ বন্ধ কৰক' },
  ocr_uploaded_alt: { en: 'Uploaded report', hi: 'अपलोड रिपोर्ट', as: 'আপল’ড কৰা ৰিপ’ৰ্ট' },

  /* ── Official Center chrome ── */
  official_title: { en: 'NEUROBUDDYY.AI Official Center', hi: 'NEUROBUDDYY.AI आधिकारिक केंद्र', as: 'NEUROBUDDYY.AI চৰকাৰী কেন্দ্ৰ' },
  official_subtitle: { en: 'Educational Prototype & Brain-Health Awareness Tool • Privacy & Support', hi: 'शैक्षणिक प्रोटोटाइप और मस्तिष्क-स्वास्थ्य जागरूकता टूल • गोपनीयता और सहायता', as: 'শিক্ষামূলক প্ৰ’ট’টাইপ আৰু মগজু-স্বাস্থ্য সজাগতা সঁজুলি • গোপনীয়তা আৰু সহায়' },
  official_close_aria: { en: 'Close Official Center', hi: 'आधिकारिक केंद्र बंद करें', as: 'চৰকাৰী কেন্দ্ৰ বন্ধ কৰক' },
  tab_about_us: { en: 'ℹ️ About Us', hi: 'ℹ️ हमारे बारे में', as: 'ℹ️ আমাৰ বিষয়ে' },
  tab_services: { en: '🩺 Services & Features', hi: '🩺 सेवाएँ और सुविधाएँ', as: '🩺 সেৱা আৰু সুবিধাসমূহ' },
  tab_privacy: { en: '🔒 Privacy Policy', hi: '🔒 गोपनीयता नीति', as: '🔒 গোপনীয়তা নীতি' },
  tab_terms: { en: '📜 Terms & Conditions', hi: '📜 नियम और शर्तें', as: '📜 চৰ্তাৱলী' },
  tab_security: { en: '🛡️ Security & Cookies', hi: '🛡️ सुरक्षा और कुकीज़', as: '🛡️ সুৰক্ষা আৰু কুকী' },
  tab_contact: { en: '📬 Contact & Support', hi: '📬 संपर्क और सहायता', as: '📬 যোগাযোগ আৰু সহায়' },
  about_what_is: { en: '1️⃣ What is NEUROBUDDYY.AI?', hi: '1️⃣ NEUROBUDDYY.AI क्या है?', as: '1️⃣ NEUROBUDDYY.AI কি?' },
  about_two_modes: { en: '2️⃣ Two Modes of Operation', hi: '2️⃣ कार्य के दो मोड', as: '2️⃣ দুটা কাৰ্য্য মোড' },
  about_patient_mode: { en: '👤 Patient Mode (Default)', hi: '👤 मरीज़ मोड (डिफ़ॉल्ट)', as: '👤 ৰোগী মোড (ডিফল্ট)' },
  about_doctor_mode: { en: '👨‍⚕️ Doctor Mode (Professional)', hi: '👨‍⚕️ डॉक्टर मोड (पेशेवर)', as: '👨‍⚕️ চিকিৎসক মোড (পেছাদাৰী)' },
  about_how_to_use: { en: '3️⃣ How to Use NEUROBUDDYY.AI', hi: '3️⃣ NEUROBUDDYY.AI कैसे उपयोग करें', as: '3️⃣ NEUROBUDDYY.AI কেনেকৈ ব্যৱহাৰ কৰিব' },
  about_disclaimer_title: { en: '⚠️ Important Disclaimer', hi: '⚠️ महत्वपूर्ण अस्वीकरण', as: '⚠️ গুৰুত্বপূৰ্ণ অৰ্থত্যাগ' },
  about_support_contact: { en: '4️⃣ Support & Contact', hi: '4️⃣ सहायता और संपर्क', as: '4️⃣ সহায় আৰু যোগাযোগ' },
  about_email_support: { en: 'Email Support', hi: 'ईमेल सहायता', as: 'ইমেইল সহায়' },
  about_phone_support: { en: 'Phone Support', hi: 'फ़ोन सहायता', as: 'ফোন সহায়' },
  about_phone_unavailable: { en: '(Currently unavailable — please use email)', hi: '(अभी उपलब्ध नहीं — कृपया ईमेल उपयोग करें)', as: '(এতিয়া উপলব্ধ নহয় — অনুগ্ৰহ কৰি ইমেইল ব্যৱহাৰ কৰক)' },
  about_project_team: { en: 'Project Team', hi: 'परियोजना टीम', as: 'প্ৰকল্প দল' },
  about_role_developer: { en: 'Developer', hi: 'डेवलपर', as: 'ডেভেলপাৰ' },
  about_role_researcher: { en: 'Researcher', hi: 'शोधकर्ता', as: 'গৱেষক' },
  about_prototype_label: { en: 'Educational Prototype & Brain-Health Awareness Tool', hi: 'शैक्षणिक प्रोटोटाइप और मस्तिष्क-स्वास्थ्य जागरूकता टूल', as: 'শিক্ষামূলক প্ৰ’ট’টাইপ আৰু মগজু-স্বাস্থ্য সজাগতা সঁজুলি' },
  about_demo_clinician: { en: 'Demo / Test Clinician (Unverified)', hi: 'डेमो / टेस्ट क्लीनिशियन (असत्यापित)', as: 'ডেমো / টেষ্ট চিকিৎসক (অযাচাইকৃত)' },
  about_capabilities: { en: '🩺 Platform Capabilities & Clinical Features', hi: '🩺 प्लेटफ़ॉर्म क्षमताएँ और नैदानिक सुविधाएँ', as: '🩺 প্লেটফৰ্মৰ সক্ষমতা আৰু চিকিৎসা সুবিধাসমূহ' },
  about_privacy_transparency: { en: '🔒 Data & Privacy Transparency', hi: '🔒 डेटा और गोपनीयता पारदर्शिता', as: '🔒 ডেটা আৰু গোপনীয়তা স্বচ্ছতা' },
  about_what_data: { en: '1. What Data Is Stored & Where', hi: '1. कौन-सा डेटा कहाँ संग्रहीत है', as: '1. কোন ডেটা ক’ত সংৰক্ষণ হয়' },
  about_your_controls: { en: '2. Your Controls (Export & Delete)', hi: '2. आपके नियंत्रण (निर्यात और हटाना)', as: '2. আপোনাৰ নিয়ন্ত্ৰণ (ৰপ্তানি আৰু মচা)' },
  about_contact_heading: { en: '3. Contact', hi: '3. संपर्क', as: '3. যোগাযোগ' },
  about_support_email_label: { en: 'Support Email:', hi: 'सहायता ईमेल:', as: 'সহায় ইমেইল:' },
  refreshed_dec2026: { en: 'Educational Prototype Release • Updated December 2026', hi: 'शैक्षणिक प्रोटोटाइप रिलीज़ • दिसंबर 2026 में अद्यतन', as: 'শিক্ষামূলক প্ৰ’ট’টাইপ মুক্তি • ডিচেম্বৰ 2026-ত আপডেট' },
  terms_effective: { en: 'Effective: December 2026', hi: 'प्रभावी: दिसंबर 2026', as: 'কাৰ্যকৰী: ডিচেম্বৰ 2026' },
  terms_not_medical: { en: '⚠️ EDUCATIONAL PROTOTYPE — NOT MEDICAL DIAGNOSIS', hi: '⚠️ शैक्षणिक प्रोटोटाइप — चिकित्सा निदान नहीं', as: '⚠️ শিক্ষামূলক প্ৰ’ট’টাইপ — চিকিৎসা নিৰ্ণয় নহয়' },
  terms_liability: { en: '2. Limitation of Liability', hi: '2. दायित्व की सीमा', as: '2. দায়িত্বৰ সীমা' },
  terms_clinician_notice: { en: '1. Clinician Accounts Notice', hi: '1. क्लीनिशियन अकाउंट सूचना', as: '1. চিকিৎসক একাউণ্ট জাননী' },
  security_cookie_title: { en: '🛡️ Security & Cookie Statement', hi: '🛡️ सुरक्षा और कुकी विवरण', as: '🛡️ সুৰক্ষা আৰু কুকী বিৱৰণ' },
  security_cookie_transparency: { en: 'Cookie Transparency', hi: 'कुकी पारदर्शिता', as: 'কুকী স্বচ্ছতা' },
  security_storage_key: { en: 'Storage Key', hi: 'संग्रहण कुंजी', as: 'সংৰক্ষণ কী' },
  security_type_col: { en: 'Type', hi: 'प्रकार', as: 'প্ৰকাৰ' },
  security_purpose_col: { en: 'Purpose', hi: 'उद्देश्य', as: 'উদ্দেশ্য' },
  security_controls: { en: 'Security Controls', hi: 'सुरक्षा नियंत्रण', as: 'সুৰক্ষা নিয়ন্ত্ৰণ' },
  contact_channels_title: { en: '📬 Official Support & Contact Channels', hi: '📬 आधिकारिक सहायता और संपर्क चैनल', as: '📬 আনুষ্ঠানিক সহায় আৰু যোগাযোগ চেনেল' },
  contact_general_support: { en: 'General Support', hi: 'सामान्य सहायता', as: 'সাধাৰণ সহায়' },
  contact_general_questions: { en: 'For questions or platform inquiries:', hi: 'प्रश्नों या प्लेटफ़ॉर्म जानकारी के लिए:', as: 'প্ৰশ্ন বা প্লেটফৰ্মৰ তথ্যৰ বাবে:' },
  contact_emergency_hotlines: { en: 'Emergency Hotlines', hi: 'आपातकालीन हॉटलाइन', as: 'জৰুৰীকালীন হটলাইন' },
  contact_acute_crises: { en: 'In acute neurological crises:', hi: 'तीव्र तंत्रिका आपातकाल में:', as: 'তীব্ৰ স্নায়ু জৰুৰী অৱস্থাত:' },
  contact_dial_label: { en: '📞 Dial', hi: '📞 कॉल करें', as: '📞 কল কৰক' },
  contact_india_label: { en: '(India)', hi: '(भारत)', as: '(ভাৰত)' },
  contact_developers_label: { en: 'Developers', hi: 'डेवलपर्स', as: 'ডেভেলপাৰসকল' },
  contact_platform_arch: { en: 'Platform architecture & engineering:', hi: 'प्लेटफ़ॉर्म वास्तुकला और इंजीनियरिंग:', as: 'প্লেটফৰ্ম স্থাপত্য আৰু অভিযান্ত্ৰিকী:' },
  contact_direct_msg_title: { en: 'Direct Message to Support Desk', hi: 'सहायता डेस्क को सीधा संदेश भेजें', as: 'সহায় ডেস্কলৈ প্ৰত্যক্ষ বাৰ্তা পঠাওক' },
  contact_send_message: { en: 'Send Message', hi: 'संदेश भेजें', as: 'বাৰ্তা পঠাওক' },
  contact_received_ok: { en: '✅ Your message has been received. Our team will follow up via email.', hi: '✅ आपका संदेश मिल गया है। हमारी टीम ईमेल से संपर्क करेगी।', as: '✅ আপোনাৰ বাৰ্তা পোৱা গ’ল। আমাৰ দলে ইমেইলৰে যোগাযোগ কৰিব।' },
  contact_name_ph: { en: 'Your Full Name', hi: 'आपका पूरा नाम', as: 'আপোনাৰ পূৰ্ণ নাম' },
  contact_email_ph: { en: 'Your Email Address', hi: 'आपका ईमेल पता', as: 'আপোনাৰ ইমেইল ঠিকনা' },
  contact_message_ph: { en: 'How can we assist you? Describe your issue or feedback...', hi: 'हम आपकी कैसे मदद कर सकते हैं? अपनी समस्या या प्रतिक्रिया लिखें...', as: 'আমি কেনেকৈ সহায় কৰিব পাৰো? আপোনাৰ সমস্যা বা মতামত লিখক...' },
  official_footer_prototype: { en: '• Educational Brain-Health Prototype', hi: '• शैक्षणिक मस्तिष्क-स्वास्थ्य प्रोटोटाइप', as: '• শিক্ষামূলক মগজু-স্বাস্থ্য প্ৰ’ট’টাইপ' },

  /* ── Consultation history / install guide ── */
  history_consult_title: { en: 'Consultation & Patient History', hi: 'परामर्श और मरीज़ इतिहास', as: 'পৰামৰ্শ আৰু ৰোগীৰ ইতিহাস' },
  history_consult_subtitle: { en: 'Records of past clinical sessions, consultations, and doctor follow-ups', hi: 'पिछले नैदानिक सत्रों, परामर्शों और डॉक्टर फॉलो-अप का रिकॉर्ड', as: 'পূৰ্বৰ চিকিৎসা সত্ৰ, পৰামৰ্শ আৰু চিকিৎসকৰ ফ’লো-আপৰ ৰেকৰ্ড' },
  history_loading_records: { en: 'Loading consultation records...', hi: 'परामर्श रिकॉर्ड लोड हो रहे हैं...', as: 'পৰামৰ্শ ৰেকৰ্ড ল’ড হৈছে...' },
  history_refresh: { en: '🔄 Refresh', hi: '🔄 ताज़ा करें', as: '🔄 নতুনকৈ ল’ড কৰক' },
  history_done: { en: 'Done', hi: 'हो गया', as: 'হ’ল' },
  install_home_title: { en: 'Add NEUROBUDDYY.AI to Home Screen', hi: 'NEUROBUDDYY.AI को होम स्क्रीन पर जोड़ें', as: 'NEUROBUDDYY.AI হোম স্ক্ৰীণত যোগ কৰক' },
  install_home_subtitle: { en: 'Get instant access — no App Store needed', hi: 'तुरंत पहुंच पाएं — ऐप स्टोर की ज़रूरत नहीं', as: 'তৎক্ষণাৎ প্ৰৱেশ পাওক — এপ ষ্ট’ৰ নালাগে' },
  install_got_it_close: { en: 'Got it — Close', hi: 'समझ गया — बंद करें', as: 'বুজি পালো — বন্ধ কৰক' },
  install_safari_share: { en: 'Tap the Share button', hi: 'Share बटन पर टैप करें', as: 'Share বুটামত টেপ কৰক' },
  install_safari_bottom: { en: 'icon at the bottom of your Safari browser bar', hi: 'आइकन Safari ब्राउज़र बार के नीचे है', as: 'আইকন Safari ব্ৰাউজাৰ বাৰৰ তলত আছে' },
  install_safari_scroll: { en: 'Scroll down in the menu', hi: 'मेनू में नीचे स्क्रॉल करें', as: 'মেনুত তললৈ স্ক্ৰ’ল কৰক' },
  install_safari_swipe: { en: 'Swipe left on the icons row, then scroll down in the list', hi: 'आइकन पंक्ति को बाएं स्वाइप करें, फिर सूची में नीचे स्क्रॉल करें', as: 'আইকন শাৰী বাওঁফালে ছোৱাইপ কৰক, তাৰ পিছত তালিকাত তললৈ স্ক্ৰ’ল কৰক' },
  install_safari_add_home: { en: 'Tap "Add to Home Screen"', hi: '"Add to Home Screen" पर टैप करें', as: '"Add to Home Screen"-ত টেপ কৰক' },
  install_safari_confirm: { en: 'in the top-right corner to confirm', hi: 'ऊपर-दाएं कोने में पुष्टि के लिए', as: 'ওপৰ-সোঁ কোণত নিশ্চিত কৰিবলৈ' },
  install_add_label: { en: 'Add', hi: 'जोड़ें', as: 'যোগ কৰক' },
  install_chrome_tap: { en: 'Tap the ⋮ menu', hi: '⋮ मेनू पर टैप करें', as: '⋮ মেনুত টেপ কৰক' },
  install_chrome_three_dots: { en: 'Three dots in the top-right corner of Chrome', hi: 'Chrome के ऊपर-दाएं कोने में तीन बिंदु', as: 'Chrome-ৰ ওপৰ-সোঁ কোণত তিনিটা বিন্দু' },
  install_chrome_add: { en: 'Tap "Add to Home screen"', hi: '"Add to Home screen" पर टैप करें', as: '"Add to Home Screen"-ত টেপ কৰক' },
  install_chrome_dropdown: { en: "You'll see this option in the dropdown menu", hi: 'यह विकल्प ड्रॉपडाउन मेनू में दिखेगा', as: 'এই বিকল্পটো ড্ৰপডাউন মেনুত দেখিব' },
  install_chrome_tap_add: { en: 'Tap "Add" to confirm', hi: 'पुष्टि के लिए "Add" पर टैप करें', as: 'নিশ্চিত কৰিবলৈ "Add"-ত টেপ কৰক' },
  install_chrome_app_icon: { en: 'The app icon will appear on your home screen instantly', hi: 'ऐप आइकन तुरंत आपकी होम स्क्रीन पर आएगा', as: 'এপ আইকন তৎক্ষণাৎ আপোনাৰ হোম স্ক্ৰীণত আহিব' },
  install_instant_launch: { en: '⚡ Instant Launch', hi: '⚡ तुरंत खुलता है', as: '⚡ তৎক্ষণাৎ খোলে' },
  install_works_offline: { en: '📵 Works Offline', hi: '📵 ऑफ़लाइन चलता है', as: '📵 অফলাইনত চলে' },
  install_notifications: { en: '🔔 Notifications', hi: '🔔 सूचनाएँ', as: '🔔 জাননী' },
  install_secure: { en: '🔒 Secure', hi: '🔒 सुरक्षित', as: '🔒 সুৰক্ষিত' },

  /* ── Consent banner (dynamic JS module) ── */
  consent_accept_continue: { en: 'Accept & Continue', hi: 'स्वीकार करें और आगे बढ़ें', as: 'গ্ৰহণ কৰি আগবাঢ়ক' },
  consent_essential_only: { en: 'Essential Only', hi: 'केवल आवश्यक', as: 'কেৱল প্ৰয়োজনীয়' },
  consent_body_part1: { en: 'Educational prototype with', hi: 'शैक्षणिक प्रोटोटाइप, जिसमें', as: 'শিক্ষামূলক প্ৰ’ট’টাইপ, য’ত আছে' },
  consent_zero_cookies: { en: '0 tracking cookies', hi: '0 ट्रैकिंग कुकीज़', as: '0 ট্ৰেকিং কুকী' },
  consent_body_part2: { en: '. Essential browser storage is used only for offline Q&A packs, selected hospital area, and your session state.', hi: '। आवश्यक ब्राउज़र संग्रह केवल ऑफ़लाइन प्रश्न पैक, चुने क्षेत्र और आपके सत्र के लिए उपयोग होता है।', as: '। প্ৰয়োজনীয় ব্ৰাউজাৰ সংৰক্ষণ কেৱল অফলাইন প্ৰশ্ন পেক, বাছনি কৰা এলেকা আৰু আপোনাৰ ছেশ্যনৰ বাবে ব্যৱহাৰ হয়।' },
  consent_title_sr: { en: 'Privacy and Local Storage Consent Notice', hi: 'गोपनीयता और लोकल संग्रहण सहमति सूचना', as: 'গোপনীয়তা আৰু স্থানীয় সংৰক্ষণ সন্মতি জাননী' },

  /* ── Toasts / alerts (showAppNotification + nbAlert surfaces) ── */
  toast_offline_sms: { en: '📵 You are offline. Emergency SMS fallback is active.', hi: '📵 आप ऑफ़लाइन हैं। आपातकालीन SMS विकल्प चालू है।', as: '📵 আপুনি অফলাইন। জৰুৰীকালীন SMS বিকল্প চালু আছে।' },
  toast_back_online: { en: '✅ Back online. Emergency system fully operational.', hi: '✅ फिर से ऑनलाइन। आपातकालीन प्रणाली पूरी तरह चालू है।', as: '✅ পুনৰ অনলাইন। জৰুৰীকালীন ব্যৱস্থা সম্পূৰ্ণৰূপে চালু আছে।' },
  toast_welcome_back: { en: 'Welcome back!', hi: 'वापसी पर स्वागत है!', as: 'আকৌ স্বাগতম!' },
  toast_reg_success: { en: '✅ Registration successful! You are now logged in.', hi: '✅ पंजीकरण सफल! आप अब लॉगिन हैं।', as: '✅ পঞ্জীয়ন সফল! আপুনি এতিয়া লগইন আছে।' },
  toast_reg_success_demo: { en: 'Registration successful! You are now logged in (Demo / Test Clinician).', hi: 'पंजीकरण सफल! आप अब लॉगिन हैं (डेमो / टेस्ट क्लीनिशियन)।', as: 'পঞ্জীয়ন সফল! আপুনি এতিয়া লগইন আছে (ডেমো / টেষ্ট চিকিৎসক)।' },
  toast_email_registered: { en: 'This email is already registered. Please login instead.', hi: 'यह ईमेल पहले से पंजीकृत है। कृपया लॉगिन करें।', as: 'এই ইমেইল ইতিমধ্যে পঞ্জীয়ন হৈছে। অনুগ্ৰহ কৰি লগইন কৰক।' },
  toast_account_other_method: { en: 'An account already exists with this email using a different sign-in method. Please login with that method first.', hi: 'इस ईमेल से पहले से अकाउंट है, पर अलग साइन-इन विधि से। कृपया पहले उसी विधि से लॉगिन करें।', as: 'এই ইমেইলৰে ইতিমধ্যে একাউণ্ট আছে, কিন্তু বেলেগ ছাইন-ইন পদ্ধতিৰে। অনুগ্ৰহ কৰি প্ৰথমে সেই পদ্ধতিৰে লগইন কৰক।' },
  toast_password_short: { en: 'Password should be at least 6 characters.', hi: 'पासवर्ड कम से कम 6 अक्षर का होना चाहिए।', as: 'পাছৱৰ্ড কমেও 6 আখৰৰ হ’ব লাগে।' },
  toast_reg_failed: { en: 'Registration failed. Please try again.', hi: 'पंजीकरण विफल हुआ। कृपया फिर प्रयास करें।', as: 'পঞ্জীয়ন বিফল হ’ল। অনুগ্ৰহ কৰি আকৌ চেষ্টা কৰক।' },
  toast_chat_cleared: { en: '🗑️ Chat history cleared.', hi: '🗑️ चैट इतिहास साफ़ किया गया।', as: '🗑️ চেট ইতিহাস মচা হ’ল।' },
  toast_support_enter: { en: 'Please enter your email and message so we can respond to your inquiry.', hi: 'कृपया अपना ईमेल और संदेश लिखें ताकि हम उत्तर दे सकें।', as: 'অনুগ্ৰহ কৰি আপোনাৰ ইমেইল আৰু বাৰ্তা লিখক যাতে আমি উত্তৰ দিব পাৰো।' },
  toast_support_signin: { en: 'Please sign in first to submit a tracked ticket, or email neurobuddyyai17@gmail.com.', hi: 'कृपया ट्रैक टिकट भेजने के लिए पहले साइन इन करें, या neurobuddyyai17@gmail.com पर ईमेल करें।', as: 'অনুগ্ৰহ কৰি ট্ৰেক টিকট পঠোৱাৰ আগতে ছাইন ইন কৰক, নাইবা neurobuddyyai17@gmail.com-লৈ ইমেইল কৰক।' },
  toast_support_offline_queued: { en: 'You appear to be offline — your message was queued on this device and will send automatically when you reconnect.', hi: 'आप ऑफ़लाइन लग रहे हैं — आपका संदेश इस डिवाइस पर कतार में है और फिर से जुड़ते ही अपने आप भेजा जाएगा।', as: 'আপুনি অফলাইন যেন লাগিছে — আপোনাৰ বাৰ্তা এই ডিভাইচত কিউত আছে আৰু পুনৰ সংযোগ হ’লেই নিজে পঠোৱা হ’ব।' },
  toast_support_failed: { en: 'Could not save support ticket. Please email neurobuddyyai17@gmail.com directly.', hi: 'सहायता टिकट सहेजा नहीं जा सका। कृपया सीधे neurobuddyyai17@gmail.com पर ईमेल करें।', as: 'সহায় টিকট সংৰক্ষণ কৰিব পৰা নগ’ল। অনুগ্ৰহ কৰি প্ৰত্যক্ষভাৱে neurobuddyyai17@gmail.com-লৈ ইমেইল কৰক।' },
  toast_doctor_session_inactive: { en: 'Doctor session not active. Please login again.', hi: 'डॉक्टर सत्र सक्रिय नहीं है। कृपया फिर लॉगिन करें।', as: 'চিকিৎসক ছেশ্যন সক্ৰিয় নহয়। অনুগ্ৰহ কৰি আকৌ লগইন কৰক।' },
  toast_status_failed_conn: { en: 'Failed to update status. Please check your internet connection.', hi: 'स्थिति अपडेट नहीं हुई। कृपया अपना इंटरनेट कनेक्शन जांचें।', as: 'অৱস্থা আপডেট নহ’ল। অনুগ্ৰহ কৰি ইণ্টাৰনেট সংযোগ পৰীক্ষা কৰক।' },
  toast_logout_failed: { en: 'Logout failed. Please try again.', hi: 'लॉगआउट विफल हुआ। कृपया फिर प्रयास करें।', as: 'লগআউট বিফল হ’ল। অনুগ্ৰহ কৰি আকৌ চেষ্টা কৰক।' },
  toast_neuroscore_registered_only: { en: '🧠 NeuroScore is a registered-user feature. Please login as a patient or doctor to access it.', hi: '🧠 न्यूरोस्कोर पंजीकृत उपयोगकर्ताओं के लिए है। कृपया मरीज़ या डॉक्टर के रूप में लॉगिन करें।', as: '🧠 নিউৰোস্ক’ৰ পঞ্জীকৃত ব্যৱহাৰকাৰীৰ বাবে। অনুগ্ৰহ কৰি ৰোগী বা চিকিৎসক হিচাপে লগইন কৰক।' },
  toast_neuroscore_free_now: { en: '🧠 NeuroScore will be a paid premium feature in a future version. For now, access is free for registered users.', hi: '🧠 न्यूरोस्कोर आगे चलकर भुगतान वाला प्रीमियम होगा। अभी पंजीकृत उपयोगकर्ताओं के लिए मुफ़्त है।', as: '🧠 নিউৰোস্ক’ৰ পিছত পেইড প্ৰিমিয়াম হ’ব। এতিয়া পঞ্জীকৃত ব্যৱহাৰকাৰীৰ বাবে বিনামূলীয়া।' },
  alert_review_consent: { en: 'Please review and accept the prototype notice and Privacy Policy consent before registering.', hi: 'कृपया पंजीकरण से पहले प्रोटोटाइप सूचना और गोपनीयता नीति सहमति जांचकर स्वीकार करें।', as: 'অনুগ্ৰহ কৰি পঞ্জীয়নৰ আগতে প্ৰ’ট’টাইপ জাননী আৰু গোপনীয়তা নীতি সন্মতি চাই গ্ৰহণ কৰক।' },
  alert_age_range: { en: 'Please enter a valid age between 1 and 120.', hi: 'कृपया 1 से 120 के बीच सही आयु लिखें।', as: 'অনুগ্ৰহ কৰি 1 আৰু 120-ৰ মাজত সঠিক বয়স লিখক।' },

  /* ── Loop Triage chrome ── */
  triage_active_check: { en: '🩺 Active Check', hi: '🩺 सक्रिय जांच', as: '🩺 সক্ৰিয় পৰীক্ষা' },
  triage_active_symptom_check: { en: 'Active Symptom Check', hi: 'सक्रिय लक्षण जांच', as: 'সক্ৰিয় লক্ষণ পৰীক্ষা' },
  triage_loop_clinical: { en: '🩺 LOOP TRIAGE · CLINICAL CHECK', hi: '🩺 LOOP TRIAGE · नैदानिक जांच', as: '🩺 LOOP TRIAGE · চিকিৎসা পৰীক্ষা' },
  triage_started_select: { en: 'Started **Symptom Check** (NHS Pathways safety check). Select or type your main symptom and severity/duration:', hi: '**Symptom Check** शुरू किया (NHS Pathways सुरक्षा जांच)। अपना मुख्य लक्षण और गंभीरता/अवधि चुनें या लिखें:', as: '**Symptom Check** আৰম্ভ হ’ল (NHS Pathways সুৰক্ষা পৰীক্ষা)। আপোনাৰ মূল লক্ষণ আৰু গুৰুত্ব/সময় বাছনি কৰক বা লিখক:' },
  triage_moderate_word: { en: 'Moderate', hi: 'मध्यम', as: 'মধ্যমীয়া' },
  triage_days_1_3: { en: '1–3 days', hi: '1–3 दिन', as: '1–3 দিন' },
  triage_home_monitoring: { en: 'MODERATE · HOME MONITORING + FAMILY ALERT ELIGIBLE', hi: 'मध्यम · घर पर निगरानी + परिवार अलर्ट योग्य', as: 'মধ্যমীয়া · ঘৰত নিৰীক্ষণ + পৰিয়াল সতৰ্কতাৰ যোগ্য' },
  triage_mild_selfcare: { en: 'MILD · SELF-CARE ONLY', hi: 'सामान्य · केवल आत्म-देखभाल', as: 'সাধাৰণ · কেৱল আত্ম-যত্ন' },
  triage_chip_fever: { en: 'Fever · Moderate (101.5°F / 1–3 days)', hi: 'बुखार · मध्यम (101.5°F / 1–3 दिन)', as: 'জ্বৰ · মধ্যমীয়া (101.5°F / 1–3 দিন)' },
  triage_chip_headache: { en: 'Headache · Mild (<24 hours)', hi: 'सिर दर्द · सामान्य (<24 घंटे)', as: 'মূৰৰ বিষ · সাধাৰণ (<24 ঘণ্টা)' },
  triage_chip_dizziness: { en: 'Dizziness · Moderate (1–3 days)', hi: 'चक्कर · मध्यम (1–3 दिन)', as: 'মূৰ ঘূৰণি · মধ্যমীয়া (1–3 দিন)' },
  triage_chip_weakness: { en: 'Post-fever weakness · Mild (<24 hours)', hi: 'बुखार के बाद कमज़ोरी · सामान्य (<24 घंटे)', as: 'জ্বৰৰ পিছৰ দুৰ্বলতা · সাধাৰণ (<24 ঘণ্টা)' },
  triage_chip_confusion: { en: 'Confusion or vision changes', hi: 'भ्रम या दृष्टि में बदलाव', as: 'বিভ্ৰান্তি বা দৃষ্টিৰ পৰিৱৰ্তন' },
  triage_chip_stiff_neck: { en: 'Stiff neck', hi: 'गर्दन में अकड़न', as: 'ডিঙি টান' },
  triage_chip_fainting: { en: 'Fainting / severe weakness', hi: 'बेहोशी / गंभीर कमज़ोरी', as: 'অজ্ঞান / তীব্ৰ দুৰ্বলতা' },
  triage_chip_cant_fluids: { en: "Can't keep fluids down", hi: 'तरल पदार्थ नहीं रख पा रहे', as: 'তৰল পদাৰ্থ ৰাখিব পৰা নাই' },
  triage_temp_question_hint: { en: '(what is your temperature if measured)', hi: '(यदि मापा हो तो आपका तापमान कितना है)', as: '(জোখা হ’লে আপোনাৰ উষ্ণতা কিমান)' },
  triage_if_in_doubt: { en: 'If in doubt, shout', hi: 'संदेह हो तो ज़ोर से बताएं', as: 'সন্দেহ হ’লে জোৰেৰে কওক' },
  neuroscore_trajectory: { en: '📈 NeuroScore Trajectory', hi: '📈 न्यूरोस्कोर का रुझान', as: '📈 নিউৰোস্ক’ৰৰ গতি' },
  neuroscore_latest: { en: 'Latest', hi: 'नवीनतम', as: 'শেহতীয়া' },
  neuroscore_baseline: { en: 'Baseline', hi: 'आधार रेखा', as: 'ভিত্তি' },
  neuroscore_delta: { en: 'Delta', hi: 'अंतर', as: 'পাৰ্থক্য' },
  neuroscore_consult_now: { en: '🩺 Consult Doctor Now', hi: '🩺 अभी डॉक्टर से मिलें', as: '🩺 এতিয়া চিকিৎসকক দেখুৱাওক' },
  neuroscore_no_checkins: { en: 'No NeuroScore check-ins yet. Complete your first wellness self-check to establish a baseline.', hi: 'अभी कोई न्यूरोस्कोर जांच नहीं है। पहला स्वास्थ्य आत्म-मूल्यांकन पूरा करके आधार बनाएं।', as: 'এতিয়াও কোনো নিউৰোস্ক’ৰ পৰীক্ষা নাই। প্ৰথম সুস্থতা আত্ম-মূল্যায়ন সম্পূৰ্ণ কৰি ভিত্তি বনাওক।' },

  /* ── PWA / install + misc panels ── */
  pwa_title_tap_share: { en: 'Tap the Share button', hi: 'Share बटन पर टैप करें', as: 'Share বুটামত টেপ কৰক' },
  pwa_bottom_bar: { en: 'icon at the bottom of your Safari browser bar', hi: 'आइकन Safari ब्राउज़र बार के नीचे है', as: 'আইকন Safari ব্ৰাউজাৰ বাৰৰ তলত আছে' },
  judge_demo_simulator_aria: { en: 'Judge Demo Simulator', hi: 'जज डेमो सिम्युलेटर', as: 'জজ ডেমো ছিমুলেটৰ' },
  display_mode_aria: { en: 'Display Mode', hi: 'डिस्प्ले मोड', as: 'প্ৰদৰ্শন মোড' },

  /* ── Category-7 well-being (crisis + supportive replies) ── */
  cat7_crisis_reply: { en: '🛑 CRISIS INTENT: If you are having thoughts of self-harm or suicide, please know your life has value and support is available. You do not have to carry this alone. Reach out immediately: India — Tele-MANAS 14416 (24/7, free, English/Hindi/Assamese) or 1-800-891-4416, or emergency 112 / 108. Assam & Northeast: Tele-MANAS 14416 supports Assamese; emergencies 112 / 108. International: text HOME to 741741 or call 988 (US/Canada). You are important, and people want to support you. Please contact a crisis line, a trusted person, or the nearest emergency room. Your life matters.', hi: '🛑 संकट सहायता: यदि आप स्वयं को नुकसान पहुँचाने या आत्महत्या के विचार रखते हैं, तो कृपया जानें कि आपके जीवन का महत्व है और सहायता उपलब्ध है। आपको यह अकेले सहना नहीं है। तुरंत संपर्क करें: भारत — टेली-MANAS 14416 (24/7, मुफ़्त, English/Hindi/Assamese) या 1-800-891-4416, या आपातकालीन 112 / 108। असम और पूर्वोत्तर: टेली-MANAS 14416 असमिया का समर्थन करता है; आपातकाल 112 / 108। अंतरराष्ट्रीय: HOME लिखकर 741741 पर संदेश करें या 988 (US/Canada) कॉल करें। आप महत्वपूर्ण हैं, और लोग आपका समर्थन करना चाहते हैं। कृपया संकट हेल्पलाइन, किसी विश्वासपात्र व्यक्ति या निकटतम आपातकालीन कक्ष से संपर्क करें। आपका जीवन मायने रखता है।', as: '🛑 সংকট সহায়: যদি আপুনি নিজকে ক্ষতি কৰা বা আত্মহত্যাৰ কথা ভাবি আছে, অনুগ্ৰহ কৰি জানক যে আপোনাৰ জীৱনৰ মূল্য আছে আৰু সহায় উপলব্ধ আছে। আপুনি এইটো অকলে বহন কৰিব নালাগে। তৎক্ষণাৎ যোগাযোগ কৰক: ভাৰত — Tele-MANAS 14416 (24/7, বিনামূলীয়া, English/Hindi/Assamese) বা 1-800-891-4416, বা জৰুৰীকালীন 112 / 108। অসম আৰু উত্তৰ-পূৰ্বাঞ্চল: Tele-MANAS 14416-য়ে অসমীয়া সমৰ্থন কৰে; জৰুৰীকালীন 112 / 108। আন্তঃৰাষ্ট্ৰীয়: HOME লিখি 741741-লৈ বাৰ্তা পঠাওক বা 988 (US/Canada) কল কৰক। আপুনি গুৰুত্বপূৰ্ণ, আৰু মানুহে আপোনাক সমৰ্থন কৰিব বিচাৰে। অনুগ্ৰহ কৰি সংকট হেল্পলাইন, বিশ্বাসযোগ্য ব্যক্তি বা ওচৰৰ জৰুৰীকালীন কোঠালৈ যোগাযোগ কৰক। আপোনাৰ জীৱন গুৰুত্বপূৰ্ণ।' },
  cat7_lonely_reply: { en: 'Loneliness can feel incredibly heavy, like being alone in a crowd. It is completely valid to feel this way, and recognizing it is the first step toward feeling better. You are not alone in feeling this way, and small steps can help you reconnect with yourself and others.', hi: 'अकेलापन बहुत भारी महसूस हो सकता है, जैसे भीड़ में भी अकेला होना। ऐसा महसूस करना पूरी तरह सही है, और इसे पहचानना बेहतर महसूस करने की दिशा में पहला कदम है। आप ऐसा महसूस करने में अकेले नहीं हैं, और छोटे कदम आपको स्वयं और दूसरों से फिर जुड़ने में मदद कर सकते हैं।', as: 'অকলশৰীয়া অনুভৱ অতি গধুৰ হ’ব পাৰে, যেন ভিৰৰ মাজতো অকলে থকা। এনেকৈ অনুভৱ কৰাটো সম্পূৰ্ণ সঠিক, আৰু ইয়াক চিনাক্ত কৰাটো ভাল অনুভৱ কৰাৰ দিশত প্ৰথম পদক্ষেপ। আপুনি এনেকৈ অনুভৱ কৰাত অকল নহয়, আৰু ছোট পদক্ষেপে আপোনাক নিজৰ আৰু আনৰ সৈতে আকৌ সংযোগ কৰাত সহায় কৰিব পাৰে।' },
  cat7_sad_reply: { en: 'Sadness is one of the most human experiences we have. When it lingers, it can feel like it will never lift, but emotions are temporary even when they do not feel that way in the moment. Be gentle with yourself today.', hi: 'उदासी सबसे मानवीय अनुभवों में से एक है। जब यह बनी रहती है, तो लगता है यह कभी हटेगी नहीं, लेकिन भावनाएं अस्थायी होती हैं, भले ही उस पल ऐसा न लगे। आज अपने प्रति कोमल रहें।', as: 'দুখ আমাৰ আটাইতকৈ মানৱীয় অভিজ্ঞতাৰ এটা। যেতিয়া ই দীঘলীয়া হয়, তেতিয়া লাগে যেন ই কেতিয়াও নাযায়, কিন্তু অনুভূতিসমূহ অস্থায়ী, সেই মুহূৰ্তত এনেকৈ নালাগিলেও। আজি নিজৰ প্ৰতি কোমল হওক।' },
  cat7_numb_reply: { en: 'Feeling numb is your mind protective response to overwhelming stress. It is common, and it does not mean something is wrong with you — it means you are surviving as best you can. Healing usually comes in small, gentle waves.', hi: 'सुन्न महसूस करना आपके मन की भारी तनाव से बचाव वाली प्रतिक्रिया है। यह आम है, और इसका मतलब यह नहीं कि आपमें कुछ ग़लत है — इसका मतलब है आप अपनी पूरी कोशिश से संभल रहे हैं। ठीक होना आमतौर पर छोटे, धीरे-धीरे कदमों में होता है।', as: 'সুন হোৱা অনুভৱটো আপোনাৰ মনৰ অভিভূত চাপৰ পৰা সুৰক্ষাৰ প্ৰতিক্ৰিয়া। ই সাধাৰণ, আৰু ইয়াৰ অৰ্থ নহয় যে আপোনাৰ কিবা ভুল আছে — ইয়াৰ অৰ্থ হ’ল আপুনি আপোনাৰ সৰ্বোচ্চ চেষ্টাৰে টিকি আছে। আৰোগ্য সাধাৰণতে সৰু, লাহে লাহে পদক্ষেপত আহে।' },
  cat7_exhausted_reply: { en: 'Constant exhaustion can be physical and emotional. When your battery feels permanently drained, it is not laziness — it is a signal that your mind and body need care, rest, and possibly support. You deserve to feel revitalized.', hi: 'लगातार थकान शारीरिक और भावनात्मक दोनों हो सकती है। जब आपकी बैटरी स्थायी रूप से ख़त्म लगती है, तो यह आलस्य नहीं है — यह संकेत है कि आपके मन और शरीर को देखभाल, आराम और संभवतः समर्थन चाहिए। आप फिर से ताज़गी महसूस करने के हक़दार हैं।', as: 'স্থায়ী ক্লান্তি শাৰীৰিক আৰু মানসিক দুয়োটা হ’ব পাৰে। যেতিয়া আপোনাৰ বেটাৰী সদায় শেষ হোৱা যেন লাগে, তেতিয়া ই অলসতা নহয় — ই সংকেত যে আপোনাৰ মন আৰু শৰীৰক যত্ন, জিৰণি আৰু সম্ভৱতঃ সহায় লাগে। আপুনি আকৌ সতেজ অনুভৱ কৰাৰ যোগ্য।' },
  cat7_anxious_reply: { en: 'Anxiety can feel like a body alarm that will not switch off. It is not all in your head — it is a real physical response. Noticing it is powerful. There are gentle, breathable ways to lower that alarm.', hi: 'चिंता शरीर के अलार्म जैसा महसूस हो सकती है जो बंद नहीं होता। यह सब आपके मन में नहीं है — यह एक वास्तविक शारीरिक प्रतिक्रिया है। इसे पहचानना सशक्त है। उस अलार्म को कम करने के हल्के, सांस-आधारित तरीके हैं।', as: 'উদ্বিগ্নতা শৰীৰৰ এলাৰ্মৰ দৰে অনুভৱ হ’ব পাৰে যিটো বন্ধ নহয়। ই আপোনাৰ মূৰতে মাত্ৰ নহয় — ই এটা প্ৰকৃত শাৰীৰিক প্ৰতিক্ৰিয়া। ইয়াক লক্ষ্য কৰাটো শক্তিশালী। সেই এলাৰ্ম কমোৱাৰ লাহে, উশাহ-ভিত্তিক উপায় আছে।' },
  cat7_bored_reply: { en: 'That restless, bored feeling where time drags and your mind keeps circling with nothing to chew on is genuinely draining. You do not need a big reason to want something more interesting — sometimes just a change of pace or a quick chat can break the loop. Would you like to talk about what would make this feeling lift, or brainstorm a small activity together?', hi: 'वह बेचैन, ऊबा हुआ भाव जहां समय खिंचता है और मन घूमता रहता है, सच में थका देने वाला है। कुछ और दिलचस्प चाहने के लिए बड़े कारण की ज़रूरत नहीं — कभी-कभी बस गति में बदलाव या छोटी बातचीत चक्र तोड़ सकती है। क्या आप बात करना चाहेंगे कि यह भाव कैसे हल्का हो, या साथ में कोई छोटी गतिविधि सोचें?', as: 'সেই অস্থিৰ, আমনি লগা অনুভৱ য’ত সময় টানি থাকে আৰু মন ঘূৰি থাকে, সঁচাকৈয়ে ক্লান্তিকৰ। কিবা বেছি ৰুচিকৰ বস্তু বিচাৰিবলৈ ডাঙৰ কাৰণ নালাগে — কেতিয়াবা কেৱল গতিৰ পৰিৱৰ্তন বা অলপ চেটে চক্ৰ ভাঙিব পাৰে। আপুনি কথা পাতিব বিচাৰে নেকি যে এই অনুভৱ কেনেকৈ হালকা হ’ব, নাইবা একেলগে কোনো সৰু কামৰ ধাৰণা কৰিম?' },
  cat7_overwhelmed_reply: { en: 'When everything feels like it is pulling at once and your mind will not stop racing, it is easy to feel swamped even if others seem to have it together. You do not have to power through alone — small pauses, one thing at a time, can help. Is there one thing weighing most heavily, or would you like to vent?', hi: 'जब सब कुछ एक साथ खींचता लगे और मन रुकना न चाहे, तो अभिभूत महसूस होना आसान है, भले ही दूसरों को सब संभला लगे। आपको अकेले ही सब सहना नहीं है — छोटे विराम, एक बार में एक काम, मदद कर सकते हैं। क्या कोई एक बात सबसे भारी लग रही है, या आप मन हल्का करना चाहेंगे?', as: 'যেতিয়া সকলো বস্তু একেলগে টানে আৰু মন বন্ধ নহয়, তেতিয়া অভিভূত অনুভৱ কৰা সহজ, আনক চালি-জাৰি লাগিলেও। আপুনি অকলে সকলো সহ্য কৰিব নালাগে — সৰু বিৰতি, এসময়ত এটা কাম, সহায় কৰিব পাৰে। কোনো এটা বস্তু আটাইতকৈ গধুৰ লাগি আছে নেকি, নাইবা আপুনি মন হালকা কৰিব বিচাৰে নেকি?' },
  cat7_unheard_reply: { en: 'Feeling frustrated and unseen really stings, especially when you are trying your best. You deserve to be heard and taken seriously. I am here with full attention — what has been happening that made you feel this way? Would you like to vent freely, or practice expressing it clearly?', hi: 'हताश और अनदेखा महसूस करना सच में चुभता है, ख़ासकर जब आप अपनी पूरी कोशिश कर रहे हों। आपको सुना जाना और गंभीरता से लिया जाना चाहिए। मैं पूरी तरह ध्यान से यहाँ हूँ — क्या हुआ जिसने आपको ऐसा महसूस कराया? क्या आप खुलकर मन हल्का करना चाहेंगे, या साफ़ तौर पर बताने का अभ्यास करेंगे?', as: 'হতাশ আৰু অদৃশ্য অনুভৱ সঁচাকৈয়ে বেয়া লাগে, বিশেষকৈ যেতিয়া আপুনি আপোনাৰ সৰ্বোচ্চ চেষ্টা কৰি আছে। আপুনি শুনা পোৱা আৰু গুৰুত্ব পোৱাৰ যোগ্য। মই সম্পূৰ্ণ মনোযোগেৰে ইয়াত আছো — কি হ’ল যিয়ে আপোনাক এনেকৈ অনুভৱ কৰালে? আপুনি মুক্তভাৱে মন হালকা কৰিব বিচাৰে নেকি, নাইবা স্পষ্টকৈ কোৱাৰ অভ্যাস কৰিব বিচাৰে নেকি?' }
};

/* ── EXTRA_PHRASES: dynamic-content phrase map (en -> hi/as) ──
   Covers Symptoms Gallery catalog (all 28: title/summary/feelsLike/
   causes/red flags/first steps), SOS & demo modals, Loop Triage chips,
   Category-7 follow-up chips, consent banner and dynamic alerts. */
var EXTRA_PHRASES = {
  /* Doctor badges & consultation steps (dynamic teleconsult UI) */
  "Official · Owner": { hi: 'आधिकारिक · स्वामी', as: 'আধিকাৰিক · স্বত্বাধিকাৰী' },
  "Demo · Test Clinician": { hi: 'डेमो · टेस्ट क्लीनिशियन', as: 'ডেমো · টেষ্ট চিকিৎসক' },
  "Verified Clinician": { hi: 'सत्यापित क्लीनिशियन', as: 'যাচাইকৃত চিকিৎসক' },
  "Doctor Details": { hi: 'डॉक्टर का विवरण', as: 'চিকিৎসকৰ বিৱৰণ' },
  "Consultation Steps": { hi: 'परामर्श के चरण', as: 'পৰামৰ্শৰ পদক্ষেপসমূহ' },
  "Step 1: Review the doctor details and prepare your symptoms": { hi: 'चरण 1: डॉक्टर का विवरण देखें और अपने लक्षण तैयार करें', as: 'পদক্ষেপ ১: চিকিৎসকৰ বিৱৰণ চাওক আৰু আপোনাৰ লক্ষণসমূহ সাজু কৰক' },
  "Step 2: You are signed in — continue to connect": { hi: 'चरण 2: आप साइन-इन हैं — जुड़ने के लिए आगे बढ़ें', as: 'পদক্ষেপ ২: আপুনি ছাইন-ইন হৈ আছে — সংযোগ কৰিবলৈ আগবাঢ়ক' },
  "Step 2: Sign in to consult this doctor": { hi: 'चरण 2: इस डॉक्टर से परामर्श के लिए साइन-इन करें', as: 'পদক্ষেপ ২: এই চিকিৎসকৰ সৈতে পৰামৰ্শ কৰিবলৈ ছাইন-ইন কৰক' },
  "Step 3: Send the consultation request / connect directly": { hi: 'चरण 3: परामर्श अनुरोध भेजें / सीधे जुड़ें', as: 'পদক্ষেপ ৩: পৰামৰ্শ অনুৰোধ পঠাওক / পোনপটীয়াকৈ সংযোগ কৰক' },
  "This is a demonstration profile and is not available for real consultations.": { hi: 'यह एक प्रदर्शन प्रोफ़ाइल है और वास्तविक परामर्श के लिए उपलब्ध नहीं है।', as: 'এইটো এটা প্ৰদৰ্শন প্ৰফাইল আৰু প্ৰকৃত পৰামৰ্শৰ বাবে উপলব্ধ নহয়।' },
  "You are browsing as a guest. Sign in to send a consultation request.": { hi: 'आप अतिथि के रूप में देख रहे हैं। परामर्श अनुरोध भेजने के लिए साइन-इन करें।', as: 'আপুনি অতিথি হিচাপে চাই আছে। পৰামৰ্শ অনুৰোধ পঠাবলৈ ছাইন-ইন কৰক।' },
  "Sign In to Consult": { hi: 'परामर्श के लिए साइन-इन करें', as: 'পৰামৰ্শ কৰিবলৈ ছাইন-ইন কৰক' },
  "Back to Doctors": { hi: 'डॉक्टरों पर वापस जाएं', as: 'চিকিৎসকসকললৈ ঘূৰি যাওক' },
  "Clinician Name": { hi: 'क्लीनिशियन का नाम', as: 'চিকিৎসকৰ নাম' },
  "Specialty": { hi: 'विशेषज्ञता', as: 'বিশেষজ্ঞতা' },
  "Current Status": { hi: 'वर्तमान स्थिति', as: 'বৰ্তমান অৱস্থা' },
  "Available Now": { hi: 'अभी उपलब्ध', as: 'এতিয়া উপলব্ধ' },
  "Currently Engaged": { hi: 'अभी व्यस्त', as: 'এতিয়া ব্যস্ত' },
  "Offline": { hi: 'ऑफ़लाइन', as: 'অফলাইন' },
  "Minimize status bar": { hi: 'स्थिति बार छोटा करें', as: 'অৱস্থা বাৰ সৰু কৰক' },
  "Expand status & consultation bar": { hi: 'स्थिति और परामर्श बार फैलाएं', as: 'অৱস্থা আৰু পৰামৰ্শ বাৰ বিস্তাৰ কৰক' },
  "Dismiss suggestions": { hi: 'सुझाव हटाएं', as: 'পৰামৰ্শ আঁতৰাওক' },
  /* 1 FAST Stroke Signs */
  "FAST Stroke Signs": { hi: 'FAST स्ट्रोक संकेत', as: 'FAST ষ্ট্ৰ’ক সংকেত' },
  "Sudden face drooping, arm weakness, or slurred speech.": { hi: 'चेहरे का अचानक लटकना, हाथ की कमज़ोरी, या अस्पष्ट बोलना।', as: 'মুখৰ হঠাৎ বেঁকা হোৱা, হাতৰ দুৰ্বলতা, নাইবা অস্পষ্ট কথা।' },
  "One side of the face feels numb or droops when smiling, one arm drifts down, or speech sounds slurred and garbled.": { hi: 'चेहरे का एक तरफ़ सुन्न होना या मुस्कुराने पर लटकना, एक हाथ का ढलकना, या बोलना अस्पष्ट और बिगड़ा हुआ लगना।', as: 'মুখৰ এটা ফাল সুন হোৱা বা হাঁহিলে লৰা, এটা হাত তললৈ যোৱা, নাইবা কথা অস্পষ্ট আৰু ভঙা লগা।' },
  "Ischemic stroke (blocked brain artery)": { hi: 'इस्केमिक स्ट्रोक (मस्तिष्क धमनी में रुकावट)', as: 'ইস্কেমিক ষ্ট্ৰ’ক (মগজুৰ ধমনী বন্ধ)' },
  "Hemorrhagic stroke (brain bleed)": { hi: 'हेमोरेजिक स्ट्रोक (मस्तिष्क में रक्तस्राव)', as: 'হেমোৰেজিক ষ্ট্ৰ’ক (মগজুত ৰক্তস্ৰাৱ)' },
  "Transient Ischemic Attack (TIA)": { hi: 'क्षणिक इस्केमिक अटैक (TIA)', as: 'ক্ষণস্থায়ী ইস্কেমিক আক্ৰমণ (TIA)' },
  "Sudden face/arm/leg weakness on one side": { hi: 'चेहरे/हाथ/पैर में एक तरफ़ अचानक कमज़ोरी', as: 'মুখ/হাত/ভৰিত এটা ফালে হঠাৎ দুৰ্বলতা' },
  "Slurred or confused speech": { hi: 'अस्पष्ट या भ्रमित बोलना', as: 'অস্পষ্ট বা বিভ্ৰান্ত কথা' },
  "Sudden vision loss or severe balance loss": { hi: 'अचानक दृष्टि जाना या गंभीर संतुलन खोना', as: 'হঠাৎ দৃষ্টি হেৰুৱা বা তীব্ৰ ভাৰসাম্য হেৰুৱা' },
  "Call 108 / 112 immediately — every minute saves brain cells": { hi: 'तुरंत 108 / 112 पर कॉल करें — हर मिनट मस्तिष्क कोशिकाएं बचाता है', as: 'তৎক্ষণাৎ 108 / 112-ত কল কৰক — প্ৰতি মিনিটে মগজুৰ কোষ বচায়' },
  "Note exact symptom onset time": { hi: 'लक्षण शुरू होने का सही समय नोट करें', as: 'লক্ষণ আৰম্ভ হোৱাৰ সঠিক সময় মনত ৰাখক' },
  "Do NOT give food, water, or aspirin without medical advice": { hi: 'चिकित्सा सलाह के बिना खाना, पानी या एस्पिरिन न दें', as: 'চিকিৎসা পৰামৰ্শ নোহোৱাকৈ খাদ্য, পানী বা এছপিৰিন নিদিব' },

  /* 2 Thunderclap */
  "Thunderclap Worst Headache": { hi: 'गर्जना जैसा सबसे भीषण सिर दर्द', as: 'গৰ্জনৰ দৰে আটাইতকৈ তীব্ৰ মূৰৰ বিষ' },
  'Sudden explosive "worst headache of my life" peaking in seconds.': { hi: 'सेकंडों में चरम पर पहुँचने वाला अचानक विस्फोटक "जीवन का सबसे भीषण सिर दर्द"।', as: 'ছেকেণ্ডতে চৰমত উপনীত হোৱা হঠাৎ বিস্ফোৰক "জীৱনৰ আটাইতকৈ তীব্ৰ মূৰৰ বিষ"।' },
  "An abrupt, blinding explosion of pain in the head reaching peak intensity within 60 seconds.": { hi: 'सिर में अचानक, चकाचौंध करने वाला दर्द का विस्फोट जो 60 सेकंड में चरम तीव्रता तक पहुँचता है।', as: 'মূৰত হঠাৎ, চকু চাট মৰা বিষৰ বিস্ফোৰণ যিটো 60 ছেকেণ্ডৰ ভিতৰত চৰম তীব্ৰতা পায়।' },
  "Subarachnoid hemorrhage (aneurysm bleed)": { hi: 'सबअरैकनॉइड रक्तस्राव (एन्यूरिज़्म रक्तस्राव)', as: 'ছাবাৰেকনয়ড ৰক্তস্ৰাৱ (এনিউৰিজম ৰক্তস্ৰাৱ)' },
  "Cerebral venous thrombosis": { hi: 'मस्तिष्क शिरा थ्रोम्बोसिस', as: 'মস্তিষ্ক শিৰা থ্ৰম্ব’ছিছ' },
  "Hypertensive crisis or arterial dissection": { hi: 'उच्च रक्तचाप संकट या धमनी विच्छेदन', as: 'উচ্চ ৰক্তচাপ সংকট নাইবা ধমনী বিচ্ছেদ' },
  "Peaks within seconds to minutes": { hi: 'सेकंडों से मिनटों में चरम पर पहुँचता है', as: 'ছেকেণ্ডৰ পৰা মিনিটৰ ভিতৰত চৰমত উপনীত হয়' },
  "Accompanied by vomiting, stiff neck, or blurred vision": { hi: 'उल्टी, गर्दन अकड़ना, या धुंधली दृष्टि साथ में हो', as: 'বমি, ডিঙি টান, নাইবা ধোঁৱা দৃষ্টিৰ সৈতে' },
  "Fainting, confusion, or seizure": { hi: 'बेहोशी, भ्रम, या दौरा', as: 'অজ্ঞান, বিভ্ৰান্তি, নাইবা খিঁচুনি' },
  "Call 108 / 112 or go to an emergency room immediately": { hi: 'तुरंत 108 / 112 पर कॉल करें या आपातकालीन कक्ष में जाएं', as: 'তৎক্ষণাৎ 108 / 112-ত কল কৰক নাইবা জৰুৰীকালীন কোঠালৈ যাওক' },
  "Keep the person calm, lying still with head slightly raised": { hi: 'व्यक्ति को शांत रखें, सिर थोड़ा ऊँचा रखकर स्थिर लिटाएं', as: 'ব্যক্তিক শান্ত ৰাখক, মূৰ অলপ ওখকৈ স্থিৰে শুৱাই ৰাখক' },
  "Do NOT take painkillers and try to sleep it off": { hi: 'दर्द की दवा न लें और सोकर ठीक करने की कोशिश न करें', as: 'বিষৰ ঔষধ নাখাব আৰু শুই ঠিক কৰিবলৈ চেষ্টা নকৰিব' },

  /* 3 Stiff neck + fever */
  "Stiff Neck + High Fever": { hi: 'गर्दन अकड़न + तेज़ बुखार', as: 'ডিঙি টান + তীব্ৰ জ্বৰ' },
  "High fever with painful inability to bend chin toward chest.": { hi: 'तेज़ बुखार के साथ ठोड़ी को छाती की ओर मोड़ने में दर्दनाक असमर्थता।', as: 'তীব্ৰ জ্বৰৰ সৈতে থুঁতৰি বুকুলৈ বেঁকা কৰিব নোৱাৰা যন্ত্ৰণাদায়ক অৱস্থা।' },
  "Intense neck rigidity and pain when flexing forward, paired with high fever, light sensitivity, or drowsiness.": { hi: 'आगे झुकने पर गर्दन में तीव्र अकड़न और दर्द, साथ में तेज़ बुखार, प्रकाश संवेदनशीलता या उनींदापन।', as: 'আগলৈ হাউলোতে ডিঙিৰ তীব্ৰ টান আৰু বিষ, লগত তীব্ৰ জ্বৰ, পোহৰ সংবেদনশীলতা বা টোপনিভাৱ।' },
  "Bacterial or viral meningitis": { hi: 'जीवाणु या वायरल मेनिन्जाइटिस', as: 'জীৱাণু বা ভাইৰেল মেনিনজাইটিছ' },
  "Encephalitis": { hi: 'एन्सेफ़लाइटिस (मस्तिष्क शोथ)', as: 'এনকেফেলাইটিছ (মগজুৰ প্ৰদাহ)' },
  "Severe deep neck space infection": { hi: 'गर्दन के गहरे स्थान का गंभीर संक्रमण', as: 'ডিঙিৰ গভীৰ ঠাইৰ তীব্ৰ সংক্ৰমণ' },
  "Inability to touch chin to chest": { hi: 'ठोड़ी को छाती छूने में असमर्थता', as: 'থুঁতৰি বুকু ছোৱাত অক্ষমতা' },
  "Purple/non-fading skin rash": { hi: 'बैंगनी/न मिटने वाला त्वचा दाना', as: 'বেঙুনীয়া/নাকমা ছালৰ ৰেশ' },
  "Confusion, extreme drowsiness, or seizures": { hi: 'भ्रम, अत्यधिक उनींदापन, या दौरे', as: 'বিভ্ৰান্তি, অতি টোপনিভাৱ, নাইবা খিঁচুনি' },
  "Seek emergency hospital care immediately (call 108 / 112)": { hi: 'तुरंत आपातकालीन अस्पताल देखभाल लें (108 / 112 पर कॉल करें)', as: 'তৎক্ষণাৎ জৰুৰীকালীন চিকিৎসালয়ত সেৱা লওক (108 / 112-ত কল কৰক)' },
  "Dim bright lights if eyes hurt": { hi: 'आँखों में दर्द हो तो तेज़ रोशनी कम करें', as: 'চকুত বিষ হ’লে উজ্জ্বল পোহৰ কমাওক' },
  "Do not delay evaluation waiting for home remedies": { hi: 'घरेलू उपायों की प्रतीक्षा में जांच में देरी न करें', as: 'ঘৰুৱা উপায়ৰ বাবে অপেক্ষা কৰি পৰীক্ষাত পলম নকৰিব' },

  /* 4 Chest pain */
  "Chest Pain / Pressure": { hi: 'सीने में दर्द / दबाव', as: 'বুকুৰ বিষ / চাপ' },
  "Squeezing, heavy, or burning chest discomfort spreading to arm or jaw.": { hi: 'दबाने वाला, भारी या जलने वाला सीने का दर्द जो हाथ या जबड़े तक फैलता है।', as: 'চেপা মৰা, গধুৰ নাইবা জ্বলা বুকুৰ বিষ যিটো হাতলৈ বা হনুলৈ বিয়পে।' },
  "Heavy pressure, tightness, or crushing pain in the center or left chest, often with cold sweat or nausea.": { hi: 'छाती के बीच या बाईं ओर भारी दबाव, कसाव या कुचलने वाला दर्द, अक्सर ठंडे पसीने या मतली के साथ।', as: 'বুকুৰ মাজ বা বাওঁফালে গধুৰ চাপ, টান নাইবা চেপি ধৰা বিষ, সাধাৰণতে ঠাণ্ডা ঘাম বা বমিভাৱৰ সৈতে।' },
  "Acute coronary syndrome / Heart attack": { hi: 'तीव्र कोरोनरी सिंड्रोम / दिल का दौरा', as: 'তীব্ৰ কোৰ’নাৰী ছিণ্ড্ৰ’ম / হাৰ্ট এটেক' },
  "Pulmonary embolism": { hi: 'फुफ्फुसीय एम्बोलिज़्म', as: 'পালম’নাৰী এম্ব’লিজম' },
  "Severe acid reflux or panic attack (must rule out cardiac first)": { hi: 'गंभीर एसिड रिफ़्लक्स या घबराहट दौरा (पहले हृदय कारण की जाँच ज़रूरी)', as: 'তীব্ৰ এছিড ৰিফ্লাক্স নাইবা আতংক আক্ৰমণ (প্ৰথমে হৃদযন্ত্ৰৰ কাৰণ বাদ দিব লাগিব)' },
  "Pain radiating to left arm, shoulder, neck, or jaw": { hi: 'दर्द का बाएं हाथ, कंधे, गर्दन या जबड़े तक फैलना', as: 'বিষ বাওঁ হাত, কান্ধ, ডিঙি নাইবা হনুলৈ বিয়পা' },
  "Cold sweating, breathlessness, or dizziness": { hi: 'ठंडा पसीना, सांस फूलना, या चक्कर', as: 'ঠাণ্ডা ঘাম, উশাহৰ কষ্ট, নাইবা মূৰ ঘূৰণি' },
  "Pain lasting more than 5 minutes at rest": { hi: 'आराम की स्थिति में 5 मिनट से अधिक दर्द', as: 'জিৰণি অৱস্থাত 5 মিনিটতকৈ অধিক বিষ' },
  "Stop all exertion, sit upright calmly, and call 108 / 112": { hi: 'सभी परिश्रम रोकें, शांति से सीधे बैठें और 108 / 112 पर कॉल करें', as: 'সকলো পৰিশ্ৰম বন্ধ কৰক, শান্তভাৱে পোনে বহক আৰু 108 / 112-ত কল কৰক' },
  "Loosen tight collar or clothing": { hi: 'तंग कॉलर या कपड़े ढीले करें', as: 'টান কলৰ বা কাপোৰ ঢিলা কৰক' },
  "Never drive yourself to the hospital": { hi: 'खुद गाड़ी चलाकर अस्पताल कभी न जाएं', as: 'নিজে গাড়ী চলাই চিকিৎসালয়লৈ কেতিয়াও নাযাব' },

  /* 5 Breathing difficulty */
  "Severe Breathing Difficulty": { hi: 'सांस लेने में गंभीर कठिनाई', as: 'উশাহ লোৱাত তীব্ৰ অসুবিধা' },
  "Gasping for air, inability to speak full sentences, or bluish lips.": { hi: 'हवा के लिए हांफना, पूरे वाक्य न बोल पाना, या नीले होंठ।', as: 'বায়ুৰ বাবে হাঁপোৱা, সম্পূৰ্ণ বাক্য ক’ব নোৱাৰা, নাইবা নীলা ওঁঠ।' },
  "Chest tightness and air hunger where each breath feels shallow or blocked, often accompanied by wheezing.": { hi: 'छाती का कसाव और हवा की कमी जहाँ हर सांस उथली या रुकी लगती है, अक्सर घरघराहट के साथ।', as: 'বুকু টান আৰু বায়ুৰ অভাৱ য’ত প্ৰতিটো উশাহ অগভীৰ বা বন্ধ লাগে, সাধাৰণতে ঘূৰঘূৰণিৰ সৈতে।' },
  "Severe asthma attack or COPD flare": { hi: 'गंभीर दमा दौरा या COPD भड़क', as: 'তীব্ৰ হাঁপানি আক্ৰমণ নাইবা COPD বৃদ্ধি' },
  "Pneumonia or fluid in lungs": { hi: 'निमोनिया या फेफड़ों में तरल', as: 'নিউম’নিয়া নাইবা হাওঁফাওঁত তৰল' },
  "Severe allergic reaction (anaphylaxis)": { hi: 'गंभीर एलर्जी प्रतिक्रिया (एनाफ़िलैक्सिस)', as: 'তীব্ৰ এলাৰ্জী প্ৰতিক্ৰিয়া (এনাফাইলেক্সিছ)' },
  "Bluish lips or fingertips (SpO2 < 92%)": { hi: 'नीले होंठ या उंगलियों के सिरे (SpO2 < 92%)', as: 'নীলা ওঁঠ নাইবা আঙুলিৰ আগ (SpO2 < 92%)' },
  "Unable to speak full sentences": { hi: 'पूरे वाक्य बोलने में असमर्थ', as: 'সম্পূৰ্ণ বাক্য ক’বলৈ অক্ষম' },
  "Chest pain, stridor, or rapid exhaustion": { hi: 'सीने में दर्द, श्वासनली की आवाज़, या शीघ्र थकान', as: 'বুকুৰ বিষ, শ্বাসনলীৰ শব্দ, নাইবা দ্ৰুত ক্লান্তি' },
  "Sit upright leaning slightly forward — do not lie flat": { hi: 'थोड़ा आगे झुककर सीधे बैठें — सपाट न लेटें', as: 'অলপ আগলৈ হাউলি পোনে বহক — চিধাকৈ নুশুব' },
  "Call 108 / 112 immediately": { hi: 'तुरंत 108 / 112 पर कॉल करें', as: 'তৎক্ষণাৎ 108 / 112-ত কল কৰক' },
  "Use prescribed rescue inhaler if already prescribed for asthma": { hi: 'यदि दमा के लिए पहले से निर्धारित बचाव इनहेलर है तो उपयोग करें', as: 'হাঁপানিৰ বাবে ইতিমধ্যে দিয়া ৰেছকিউ ইনহেলাৰ থাকিলে ব্যৱহাৰ কৰক' },

  /* 6 Fainting */
  "Fainting / Blackout": { hi: 'बेहोशी / होश खोना', as: 'অজ্ঞান / চেতনা হেৰুৱা' },
  "Brief or prolonged loss of consciousness or sudden collapse.": { hi: 'संक्षिप्त या लंबी अवधि की बेहोशी या अचानक गिरना।', as: 'চমু বা দীঘলীয়া চেতনা হেৰুৱা নাইবা হঠাৎ পৰি যোৱা।' },
  "Sudden tunnel vision, ringing ears, cold sweat, followed by collapsing and losing awareness.": { hi: 'अचानक सुरंग जैसी दृष्टि, कानों में घंटी, ठंडा पसीना, फिर गिरना और होश खोना।', as: 'হঠাৎ টানেল-দৰ্শন, কাণত টিলিং, ঠাণ্ডা ঘাম, তাৰ পিছত পৰি যোৱা আৰু সজাগতা হেৰুৱা।' },
  "Heart rhythm disturbance (arrhythmia)": { hi: 'हृदय ताल में गड़बड़ी (अतालता)', as: 'হৃদস্পন্দনৰ ব্যাঘাত (এৰিথমিয়া)' },
  "Vasovagal syncope or severe dehydration": { hi: 'वेसोवैगल बेहोशी या गंभीर निर्जलीकरण', as: 'ভেছ’ভেগেল অজ্ঞান নাইবা তীব্ৰ পানীশূন্যতা' },
  "Low blood sugar, stroke, or seizure": { hi: 'कम रक्त शर्करा, स्ट्रोक, या दौरा', as: 'তেজৰ চেনি কম, ষ্ট্ৰ’ক, নাইবা খিঁচুনি' },
  "Does not wake up within 1 minute": { hi: '1 मिनट के भीतर होश न आए', as: '1 মিনিটৰ ভিতৰত সজাগ নহয়' },
  "Occurred during exercise or with chest pain/palpitations": { hi: 'व्यायाम के दौरान या सीने के दर्द/धड़कन के साथ हुआ', as: 'ব্যায়ামৰ সময়ত নাইবা বুকুৰ বিষ/ধপধপনিৰ সৈতে ঘটিছে' },
  "Head injury from the fall or tongue biting": { hi: 'गिरने से सिर की चोट या जीभ काटना', as: 'পৰি যোৱাৰ পৰা মূৰৰ আঘাত নাইবা জিভা কামোৰা' },
  "Lay the person flat on their back and check breathing": { hi: 'व्यक्ति को पीठ के बल सपाट लिटाएं और सांस जांचें', as: 'ব্যক্তিক পিঠৰ ওপৰত শুৱাই দিয়ক আৰু উশাহ পৰীক্ষা কৰক' },
  "If unresponsive or breathing normally after collapse, turn gently onto one side": { hi: 'यदि अनुत्तरदायी हो या गिरने के बाद सांस सामान्य हो, तो धीरे से करवट में लिटाएं', as: 'যদি সঁহাৰি নিদিয়ে বা পৰি যোৱাৰ পিছত উশাহ স্বাভাৱিক থাকে, লাহেকৈ এটা কাষলৈ ঘূৰাই দিয়ক' },
  "Call 108 / 112 if slow to wake, injured, or elderly": { hi: 'धीरे होश आए, चोट लगी हो या बुज़ुर्ग हों तो 108 / 112 पर कॉल करें', as: 'লাহেকৈ সজাগ হ’লে, আঘাত পালে নাইবা বয়স্ক হ’লে 108 / 112-ত কল কৰক' },

  /* 7 Migraine */
  "Migraine / One-Sided Headache": { hi: 'माइग्रेन / एक तरफ़ का सिर दर्द', as: 'মাইগ্ৰেইন / এটা ফালৰ মূৰৰ বিষ' },
  "Throbbing one-sided head pain with nausea or light/sound sensitivity.": { hi: 'मतली या प्रकाश/ध्वनि संवेदनशीलता के साथ एक तरफ़ चुभता सिर दर्द।', as: 'বমিভাৱ বা পোহৰ/শব্দ সংবেদনশীলতাৰ সৈতে এটা ফালৰ ধপধপীয়া মূৰৰ বিষ।' },
  "Pulsating moderate-to-severe pain on one temple or behind one eye, sometimes preceded by zig-zag visual aura.": { hi: 'एक कनपटी या एक आँख के पीछे मध्यम-से-गंभीर धड़कन वाला दर्द, कभी-कभी ज़िगज़ैग दृश्य आभा से पहले।', as: 'এটা কাণশিৰি নাইবা এটা চকুৰ পিছত মধ্যমৰ পৰা তীব্ৰ ধপধপীয়া বিষ, কেতিয়াবা জিগজাগ দৃশ্য আভাৰ আগতে।' },
  "Neurovascular migraine trigger": { hi: 'तंत्रिका-वाहिका माइग्रेन ट्रिगर', as: 'স্নায়ু-ৰক্তনলী মাইগ্ৰেইন ট্ৰিগাৰ' },
  "Missed meals, dehydration, or irregular sleep": { hi: 'भोजन छूटना, निर्जलीकरण, या अनियमित नींद', as: 'খাদ্য বাদ, পানীশূন্যতা, নাইবা অনিয়মিত টোপনি' },
  "Bright glare, strong odors, or hormonal shifts": { hi: 'तेज़ चमक, तीव्र गंध, या हार्मोन बदलाव', as: 'উজ্জ্বল চমক, তীব্ৰ গোন্ধ, নাইবা হৰম’ন পৰিৱৰ্তন' },
  "First-ever severe headache after age 50": { hi: '50 वर्ष की आयु के बाद पहला गंभीर सिर दर्द', as: '50 বছৰ বয়সৰ পিছত প্ৰথমবাৰ তীব্ৰ মূৰৰ বিষ' },
  "Accompanied by fever, weakness, or slurred speech": { hi: 'बुखार, कमज़ोरी, या अस्पष्ट बोलने के साथ', as: 'জ্বৰ, দুৰ্বলতা, নাইবা অস্পষ্ট কথাৰ সৈতে' },
  "Headache steadily worsening over days": { hi: 'दर्द का दिनों में लगातार बढ़ना', as: 'বিষৰ দিন অনুসৰি ক্ৰমাগত বৃদ্ধি' },
  "Rest in a quiet, dark room and sip water": { hi: 'शांत, अंधेरे कमरे में आराम करें और पानी पिएं', as: 'শান্ত, এন্ধাৰ কোঠাত জিৰণি লওক আৰু পানী খাওক' },
  "Apply a cool compress to forehead or temples": { hi: 'माथे या कनपटियों पर ठंडी पट्टी लगाएं', as: 'কপাল বা কাণশিৰিত ঠাণ্ডা কাপোৰ দিয়ক' },
  "Consult a doctor if migraines occur > 4 days/month": { hi: 'यदि माइग्रेन महीने में 4 दिन से अधिक हो तो डॉक्टर से मिलें', as: 'মাহত 4 দিনতকৈ অধিক মাইগ্ৰেইন হ’লে চিকিৎসকক দেখুৱাওক' },

  /* 8 Tension headache */
  "Tension Headache": { hi: 'तनाव सिर दर्द', as: 'টেনশ্যন মূৰৰ বিষ' },
  "Dull tight band-like ache across forehead, temples, or back of neck.": { hi: 'माथे, कनपटियों या गर्दन के पिछले हिस्से में फैला सुस्त, कसा बैंड जैसा दर्द।', as: 'কপাল, কাণশিৰি নাইবা ডিঙিৰ পিছফালে বিয়পা ভোতা, টান বেণ্ডৰ দৰে বিষ।' },
  "Steady dull pressure squeezing both sides of the head like a tight headband, without throbbing.": { hi: 'बिना चुभन के, तंग सिरपट्टी की तरह सिर के दोनों ओर स्थिर सुस्त दबाव।', as: 'ধপধপনি নোহোৱাকৈ, টান হেডবেণ্ডৰ দৰে মূৰৰ দুয়ো ফালে স্থিৰ ভোতা চাপ।' },
  "Mental stress or prolonged screen posture": { hi: 'मानसिक तनाव या लंबे समय तक स्क्रीन मुद्रा', as: 'মানসিক চাপ নাইবা দীঘলীয়া স্ক্ৰীণ ভংগী' },
  "Neck and shoulder muscle tightness": { hi: 'गर्दन और कंधे की मांसपेशियों में कसाव', as: 'ডিঙি আৰু কান্ধৰ পেশী টান' },
  "Dehydration or eye strain": { hi: 'निर्जलीकरण या आँखों पर ज़ोर', as: 'পানীশূন্যতা নাইবা চকুৰ চাপ' },
  "Sudden thunderclap onset": { hi: 'अचानक गर्जना जैसी शुरुआत', as: 'হঠাৎ গৰ্জন-দৰে আৰম্ভণি' },
  "Fever, confusion, or vision changes": { hi: 'बुखार, भ्रम, या दृष्टि बदलाव', as: 'জ্বৰ, বিভ্ৰান্তি, নাইবা দৃষ্টি পৰিৱৰ্তন' },
  "Pain after a head blow": { hi: 'सिर पर चोट के बाद दर्द', as: 'মূৰত আঘাতৰ পিছত বিষ' },
  "Take a 15-minute screen break and hydrate": { hi: '15 मिनट स्क्रीन से विराम लें और पानी पिएं', as: '15 মিনিট স্ক্ৰীণৰ পৰা বিৰতি লওক আৰু পানী খাওক' },
  "Gently stretch neck and shoulders or use warm neck compress": { hi: 'गर्दन और कंधों को धीरे से फैलाएं या गर्म पट्टी दें', as: 'ডিঙি আৰু কান্ধ লাহেকৈ টানক নাইবা গৰম সেক দিয়ক' },
  "Practice slow breathing and ensure 7–8 hours sleep": { hi: 'धीमी सांस का अभ्यास करें और 7–8 घंटे नींद सुनिश्चित करें', as: 'লাহে উশাহৰ অভ্যাস কৰক আৰু 7–8 ঘণ্টা টোপনি নিশ্চিত কৰক' },

  /* 9 Vertigo */
  "Vertigo / Room Spinning": { hi: 'चक्कर / कमरा घूमना', as: 'মূৰ ঘূৰণি / কোঠা ঘূৰা' },
  "False sensation that the room is spinning when turning head or lying down.": { hi: 'सिर घुमाते या लेटते समय कमरा घूमने का झूठा अहसास।', as: 'মূৰ ঘূৰালে নাইবা শুলে কোঠা ঘূৰাৰ মিছা অনুভূতি।' },
  "Sudden spinning dizziness lasting seconds to hours, worsened by rolling over in bed or looking up.": { hi: 'सेकंडों से घंटों तक रहने वाला अचानक घूमने वाला चक्कर, बिस्तर में करवट लेने या ऊपर देखने से बढ़ता है।', as: 'ছেকেণ্ডৰ পৰা ঘণ্টা ধৰি থকা হঠাৎ ঘূৰণি, বিছনাত বাগৰোতে বা ওপৰলৈ চালে বাঢ়ে।' },
  "BPPV (inner ear crystal displacement)": { hi: 'BPPV (भीतरी कान के क्रिस्टल का खिसकना)', as: 'BPPV (ভিতৰ কাণৰ ক্ৰিষ্টেল স্থানচ্যুতি)' },
  "Vestibular neuritis / ear infection": { hi: 'वेस्टिबुलर न्यूराइटिस / कान संक्रमण', as: 'ভেষ্টিবুলাৰ নিউৰাইটিছ / কাণৰ সংক্ৰমণ' },
  "Brainstem or cerebellar stroke (rare but critical)": { hi: 'मस्तिष्क स्तंभ या अनुमस्तिष्क स्ट्रोक (दुर्लभ पर गंभीर)', as: 'ব্ৰেইনষ্টেম নাইবা চেৰেবেলাৰ ষ্ট্ৰ’ক (দুৰ্লভ কিন্তু সংকটজনক)' },
  "Double vision, slurred speech, or swallowing trouble": { hi: 'दोहरी दृष्टि, अस्पष्ट बोलना, या निगलने में कठिनाई', as: 'দ্বৈত দৃষ্টি, অস্পষ্ট কথা, নাইবা গিলাত অসুবিধা' },
  "Weakness/numbness in face or limbs": { hi: 'चेहरे या अंगों में कमज़ोरी/सुन्नता', as: 'মুখ বা অংগত দুৰ্বলতা/সুন ভাৱ' },
  "Inability to walk without falling": { hi: 'बिना गिरे चलने में असमर्थता', as: 'নপৰাকৈ খোজ কাঢ়িবলৈ অক্ষমতা' },
  "Sit or lie still with eyes fixed on a stationary point": { hi: 'स्थिर बिंदु पर आँखें टिकाकर शांति से बैठें या लेटें', as: 'স্থিৰ বিন্দুত চকু স্থিৰ কৰি শান্তভাৱে বহক বা শুওক' },
  "Move head slowly and avoid sudden bending": { hi: 'सिर धीरे घुमाएं और अचानक झुकने से बचें', as: 'মূৰ লাহেকৈ ঘূৰাওক আৰু হঠাৎ হাউলোৱা এৰাই চলক' },
  "See a doctor for Epley maneuver or central vertigo screening": { hi: 'एप्ले maneuver या केंद्रीय चक्कर जांच के लिए डॉक्टर को दिखाएं', as: 'এপ্লে মেন’ৱাৰ নাইবা কেন্দ্ৰীয় মূৰ ঘূৰণি পৰীক্ষাৰ বাবে চিকিৎসকক দেখুৱাওক' },

  /* 10 Numbness */
  "Sudden Numbness or Tingling": { hi: 'अचानक सुन्नता या झुनझुनी', as: 'হঠাৎ সুন ভাৱ নাইবা চিৰচিৰণি' },
  "Pins-and-needles or loss of feeling in face, arm, hand, or leg.": { hi: 'चेहरे, हाथ, हथेली या पैर में सूई चुभने जैसा अहसास या सुन्नता।', as: 'মুখ, হাত, হাতৰ তলুৱা নাইবা ভৰিত বেজি বিন্ধাৰ দৰে ভাৱ নাইবা অনুভূতি হেৰুৱা।' },
  'Prickling "pins and needles", dead weight, or reduced touch sensation in a limb or side of the body.': { hi: 'झुनझुनी, भारीपन, या शरीर के किसी अंग/तरफ़ में स्पर्श संवेदना कम होना।', as: 'চিৰচিৰণি, গধুৰ ভাৱ, নাইবা শৰীৰৰ কোনো অংগ/ফালে স্পৰ্শ অনুভূতি কমা।' },
  "Peripheral nerve compression (carpal tunnel / disc)": { hi: 'परिधीय तंत्रिका दबाव (कार्पल टनल / डिस्क)', as: 'পেৰিফেৰেল স্নায়ু চাপ (কাৰ্পেল টানেল / ডিস্ক)' },
  "Diabetic neuropathy or Vitamin B12 deficiency": { hi: 'मधुमेह तंत्रिका रोग या विटामिन B12 की कमी', as: 'ডায়েবেটিক স্নায়ুৰোগ নাইবা ভিটামিন B12-ৰ অভাৱ' },
  "TIA / Stroke (if sudden and one-sided)": { hi: 'TIA / स्ट्रोक (यदि अचानक और एक तरफ़ हो)', as: 'TIA / ষ্ট্ৰ’ক (যদি হঠাৎ আৰু এটা ফালে হয়)' },
  "Sudden onset affecting one side of face, arm, or leg": { hi: 'चेहरे, हाथ या पैर के एक तरफ़ को प्रभावित करने वाली अचानक शुरुआत', as: 'মুখ, হাত নাইবা ভৰিৰ এটা ফালত প্ৰভাৱ পেলোৱা হঠাৎ আৰম্ভণি' },
  "Combined with weakness or speech difficulty": { hi: 'कमज़ोरी या बोलने में कठिनाई के साथ', as: 'দুৰ্বলতা নাইবা কথা ক’বলৈ অসুবিধাৰ সৈতে' },
  "Numbness in groin/saddle area with bladder trouble": { hi: 'मूत्राशय समस्या के साथ कमर/जांघ क्षेत्र में सुन्नता', as: 'মূত্ৰাশয়ৰ সমস্যাৰ সৈতে কঁকাল/উৰু অঞ্চলত সুন ভাৱ' },
  "Check FAST signs immediately if onset is sudden": { hi: 'यदि अचानक शुरुआत हो तो तुरंत FAST संकेत जांचें', as: 'হঠাৎ আৰম্ভণি হ’লে তৎক্ষণাৎ FAST সংকেত পৰীক্ষা কৰক' },
  "Change posture if a limb merely fell asleep": { hi: 'यदि अंग केवल सुन्न हो गया हो तो मुद्रा बदलें', as: 'যদি অংগটো কেৱল সুন হৈছে, ভংগী সলনি কৰক' },
  "Book a neurological check for persistent or recurring tingling": { hi: 'लगातार या बार-बार झुनझुनी के लिए तंत्रिका जांच कराएं', as: 'স্থায়ী নাইবা পুনৰ হোৱা চিৰচিৰণিৰ বাবে স্নায়ু পৰীক্ষা বুক কৰক' },

  /* 11 Tremor */
  "Hand Tremor / Shaking": { hi: 'हाथ का कंपकंपी / कांपना', as: 'হাতৰ কম্পন / জোকাৰণি' },
  "Involuntary rhythmic shaking of fingers, hands, or head.": { hi: 'उंगलियों, हाथों या सिर का अनैच्छिक लयबद्ध कांपना।', as: 'আঙুলি, হাত নাইবা মূৰৰ অনিচ্ছাকৃত ছন্দবদ্ধ কম্পন।' },
  "Unsteady trembling when holding a cup or resting hands in your lap, often worse during stress or fatigue.": { hi: 'कप पकड़ते या हाथ गोद में रखते समय अस्थिर कंपकंपी, अक्सर तनाव या थकान में बदतर।', as: 'কাপ ধৰোতে নাইবা হাত কোলাত ৰাখোতে অস্থিৰ কম্পন, সাধাৰণতে চাপ নাইবা ক্লান্তিত বেছি।' },
  "Essential tremor": { hi: 'आवश्यक कंपकंपी (एसेंशियल ट्रेमर)', as: 'এছেনচিয়েল ট্ৰেমৰ' },
  "Excess caffeine, anxiety, or thyroid overactivity": { hi: 'अत्यधिक कैफ़ीन, चिंता, या थायरॉइड अति-सक्रियता', as: 'অতিরিক্ত কেফেইন, উদ্বিগ্নতা, নাইবা থাইৰয়েড অতি-সক্ৰিয়তা' },
  "Parkinsonism or medication side effects": { hi: 'पार्किन्सनिज़्म या दवा के दुष्प्रभाव', as: 'পাৰ্কিনছনিজম নাইবা ঔষধৰ পাৰ্শ্বক্ৰিয়া' },
  "Sudden onset with weakness or slurred speech": { hi: 'कमज़ोरी या अस्पष्ट बोलने के साथ अचानक शुरुआत', as: 'দুৰ্বলতা নাইবা অস্পষ্ট কথাৰ সৈতে হঠাৎ আৰম্ভণি' },
  "Slowness, stiffness, and shuffling walk": { hi: 'धीमापन, अकड़न, और घसीटती चाल', as: 'লেহেমীয়া, টান, আৰু চেঁচৰাই খোজ' },
  "Sweating, racing heart, and shakiness (low sugar)": { hi: 'पसीना, तेज़ धड़कन, और कंपकंपी (कम शर्करा)', as: 'ঘাম, দ্ৰুত ধপধপনি, আৰু কম্পন (চেনি কম)' },
  "Check blood sugar if accompanied by sweating/hunger": { hi: 'पसीना/भूख के साथ हो तो रक्त शर्करा जांचें', as: 'ঘাম/ভোকৰ সৈতে হ’লে তেজৰ চেনি পৰীক্ষা কৰক' },
  "Cut back on excess caffeine and track when shaking appears (rest vs action)": { hi: 'अत्यधिक कैफ़ीन कम करें और नोट करें कंपकंपी कब होती है (आराम बनाम क्रिया)', as: 'অতিরিক্ত কেফেইন কমাওক আৰু কম্পন কেতিয়া হয় মনত ৰাখক (জিৰণি বনাম কাম)' },
  "Record a short video to show a neurologist": { hi: 'तंत्रिका विशेषज्ञ को दिखाने के लिए छोटा वीडियो रिकॉर्ड करें', as: 'স্নায়ু বিশেষজ্ঞক দেখুৱাবলৈ চমু ভিডিঅ’ ৰেকৰ্ড কৰক' },

  /* 12 Seizure */
  "Seizure / Fits Warning": { hi: 'दौरा / मिर्गी चेतावनी', as: 'খিঁচুনি / মৃগী সতৰ্কতা' },
  "Uncontrolled jerking, blank staring spells, or post-episode confusion.": { hi: 'अनियंत्रित झटके, खाली घूरने के दौरे, या घटना के बाद भ्रम।', as: 'অনিয়ন্ত্ৰিত জোকাৰণি, শূন্য চোৱাৰ মূহূৰ্ত, নাইবা ঘটনাৰ পিছত বিভ্ৰান্তি।' },
  "Sudden aura (strange smell/rising stomach feeling), followed by blank staring or rhythmic limb jerking and drowsiness.": { hi: 'अचानक आभा (अजीब गंध/पेट में उठती भावना), फिर खाली घूरना या लयबद्ध अंग झटके और उनींदापन।', as: 'হঠাৎ আভা (অদ্ভুত গোন্ধ/পেটত উঠা ভাৱ), তাৰ পিছত শূন্য চোৱা নাইবা ছন্দবদ্ধ অংগ জোকাৰণি আৰু টোপনিভাৱ।' },
  "Epilepsy or missed anti-seizure dose": { hi: 'मिर्गी या दौरे-रोधी दवा छूटना', as: 'মৃগী নাইবা খিঁচুনি-ৰোধী ঔষধ বাদ পৰা' },
  "High fever (febrile seizure in children) or brain infection": { hi: 'तेज़ बुखार (बच्चों में फेब्राइल दौरा) या मस्तिष्क संक्रमण', as: 'তীব্ৰ জ্বৰ (শিশুৰ জ্বৰজনিত খিঁচুনি) নাইবা মগজুৰ সংক্ৰমণ' },
  "Low blood sugar, severe electrolyte drop, or head injury": { hi: 'कम रक्त शर्करा, इलेक्ट्रोलाइट में भारी गिरावट, या सिर की चोट', as: 'তেজৰ চেনি কম, ইলেক্ট্ৰ’লাইট তীব্ৰ হ্ৰাস, নাইবা মূৰৰ আঘাত' },
  "Seizure lasting > 5 minutes": { hi: '5 मिनट से अधिक समय तक दौरा', as: '5 মিনিটতকৈ অধিক সময় ধৰি খিঁচুনি' },
  "Repeated fits without waking up in between": { hi: 'बीच में होश आए बिना बार-बार दौरे', as: 'মাজত সজাগ নোহোৱাকৈ পুনৰ পুনৰ খিঁচুনি' },
  "First-ever seizure, pregnancy, or breathing difficulty": { hi: 'पहली बार दौरा, गर्भावस्था, या सांस लेने में कठिनाई', as: 'প্ৰথমবাৰ খিঁচুনি, গৰ্ভাৱস্থা, নাইবা উশাহ লোৱাত অসুবিধা' },
  "Turn the person gently onto their side and cushion their head": { hi: 'व्यक्ति को धीरे से करवट में लिटाएं और सिर के नीचे नरम सहारा दें', as: 'ব্যক্তিক লাহেকৈ কাষলৈ ঘূৰাই শুৱাই দিয়ক আৰু মূৰৰ তলত নৰম গাৰু দিয়ক' },
  "NEVER force anything into their mouth or restrain limbs": { hi: 'उनके मुंह में कुछ भी न डालें और अंगों को न रोकें', as: 'তেওঁৰ মুখত একো সুমুৱাই নিদিব আৰু অংগ বান্ধি নৰাখিব' },
  "Time the episode and call 108 / 112 if > 5 minutes or first seizure": { hi: 'घटना का समय नोट करें और 5 मिनट से अधिक या पहला दौरा हो तो 108 / 112 पर कॉल करें', as: 'ঘটনাৰ সময় মনত ৰাখক আৰু 5 মিনিটতকৈ অধিক নাইবা প্ৰথম খিঁচুনি হ’লে 108 / 112-ত কল কৰক' },

  /* 13 Confusion */
  "Sudden Confusion / Memory Fog": { hi: 'अचानक भ्रम / याददाश्त धुंध', as: 'হঠাৎ বিভ্ৰান্তি / স্মৃতি কুঁৱলী' },
  "Disorientation to time/place, trouble finding words, or new forgetfulness.": { hi: 'समय/स्थान का भ्रम, सही शब्द न मिलना, या नई भूलने की समस्या।', as: 'সময়/ঠাইৰ বিভ্ৰান্তি, শব্দ বিচাৰিবলৈ অসুবিধা, নাইবা নতুন পাহৰণি।' },
  "Mental fog, repeating questions, forgetting recent conversations, or feeling suddenly confused.": { hi: 'मानसिक धुंध, एक ही प्रश्न दोहराना, हाल की बातचीत भूलना, या अचानक भ्रम महसूस होना।', as: 'মানসিক কুঁৱলী, একে প্ৰশ্ন পুনৰাবৃত্তি, শেহতীয়া কথা পাহৰা, নাইবা হঠাৎ বিভ্ৰান্তি অনুভৱ।' },
  "Vitamin B12 deficiency or thyroid imbalance": { hi: 'विटामिन B12 की कमी या थायरॉइड असंतुलन', as: 'ভিটামিন B12-ৰ অভাৱ নাইবা থাইৰয়েড অসাম্য' },
  "Infection (UTI/fever in elderly) or dehydration": { hi: 'संक्रमण (बुज़ुर्गों में UTI/बुखार) या निर्जलीकरण', as: 'সংক্ৰমণ (বয়স্কৰ UTI/জ্বৰ) নাইবা পানীশূন্যতা' },
  "Medication side effects, stroke, or cognitive decline": { hi: 'दवा के दुष्प्रभाव, स्ट्रोक, या संज्ञानात्मक गिरावट', as: 'ঔষধৰ পাৰ্শ্বক্ৰিয়া, ষ্ট্ৰ’ক, নাইবা জ্ঞানীয় অৱনতি' },
  "Appeared abruptly over minutes or hours": { hi: 'मिनटों या घंटों में अचानक प्रकट हो', as: 'মিনিট নাইবা ঘণ্টাৰ ভিতৰত হঠাৎ দেখা দিয়ক' },
  "Paired with fever, slurred speech, or one-sided weakness": { hi: 'बुखार, अस्पष्ट बोलना, या एक तरफ़ कमज़ोरी के साथ', as: 'জ্বৰ, অস্পষ্ট কথা, নাইবা এটা ফালৰ দুৰ্বলতাৰ সৈতে' },
  "Getting lost in familiar places": { hi: 'परिचित स्थानों में रास्ता भूलना', as: 'পৰিচিত ঠাইত বাট হেৰুৱা' },
  "If sudden, treat as urgent medical evaluation (rule out stroke/low sugar)": { hi: 'यदि अचानक हो, तो तत्काल चिकित्सा जांच कराएं (स्ट्रोक/कम शर्करा की जाँच)', as: 'যদি হঠাৎ হয়, তৎক্ষণাৎ চিকিৎসা মূল্যায়ন লওক (ষ্ট্ৰ’ক/চেনি কম বাদ দিবলৈ)' },
  "Check hydration, medications, and recent fever": { hi: 'पानी की स्थिति, दवाएं, और हाल का बुखार जांचें', as: 'পানীৰ অৱস্থা, ঔষধসমূহ, আৰু শেহতীয়া জ্বৰ পৰীক্ষা কৰক' },
  "Schedule blood tests (B12, TSH, electrolytes) with a doctor": { hi: 'डॉक्टर के साथ रक्त जांच (B12, TSH, इलेक्ट्रोलाइट) कराएं', as: 'চিকিৎসকৰ সৈতে তেজ পৰীক্ষা (B12, TSH, ইলেক্ট্ৰ’লাইট) কৰাওক' },

  /* 14 Bell's palsy */
  "Bell's Palsy / Facial Weakness": { hi: 'बेल्स पाल्सी / चेहरे की कमज़ोरी', as: 'বেলছ পালছি / মুখৰ দুৰ্বলতা' },
  "Sudden weakness on one side of the face affecting eyebrow, eye closure, or smile.": { hi: 'चेहरे के एक तरफ़ अचानक कमज़ोरी जो भौंह, आँख बंद करने या मुस्कुराहट को प्रभावित करे।', as: 'মুখৰ এটা ফালে হঠাৎ দুৰ্বলতা যিয়ে ভ্ৰু, চকু বন্ধ কৰা নাইবা হাঁহিক প্ৰভাৱিত কৰে।' },
  "One side of the face feels stiff or droopy, eye waters or struggles to blink shut, and taste may feel altered.": { hi: 'चेहरे का एक तरफ़ कड़ा या लटका लगे, आँख में पानी आए या पलक बंद करने में कठिनाई हो, और स्वाद बदला लगे।', as: 'মুখৰ এটা ফাল টান বা লৰা লাগে, চকুত পানী আহে নাইবা চকু জাপিবলৈ কষ্ট হয়, আৰু সোৱাদ সলনি লাগিব পাৰে।' },
  "Bell’s palsy (facial nerve inflammation)": { hi: 'बेल्स पाल्सी (चेहरे की तंत्रिका शोथ)', as: 'বেলছ পালছি (মুখৰ স্নায়ু প্ৰদাহ)' },
  "Acute stroke (must always be ruled out urgently!)": { hi: 'तीव्र स्ट्रोक (तुरंत जाँच कर हमेशा खारिज करें!)', as: 'তীব্ৰ ষ্ট্ৰ’ক (সদায় তৎক্ষণাৎ বাদ দিব লাগিব!)' },
  "Ear infection or shingles near the ear": { hi: 'कान का संक्रमण या कान के पास शिंगल्स', as: 'কাণৰ সংক্ৰমণ নাইবা কাণৰ ওচৰত শ্বিংগলছ' },
  "Forehead can still wrinkle normally (higher stroke suspicion!)": { hi: 'माथे पर सामान्य झुर्रियां बन सकें (स्ट्रोक का अधिक संदेह!)', as: 'কপালত স্বাভাৱিকভাৱে কুঁচ দিব পাৰে (ষ্ট্ৰ’কৰ অধিক সন্দেহ!)' },
  "Arm/leg weakness or slurred speech alongside facial droop": { hi: 'चेहरे के लटकने के साथ हाथ/पैर कमज़ोरी या अस्पष्ट बोलना', as: 'মুখ লৰাৰ সৈতে হাত/ভৰি দুৰ্বলতা নাইবা অস্পষ্ট কথা' },
  "Severe ear pain or blisters": { hi: 'कान में गंभीर दर्द या छाले', as: 'কাণত তীব্ৰ বিষ নাইবা ফোহা' },
  "Seek urgent medical assessment the same day to rule out stroke": { hi: 'स्ट्रोक खारिज करने के लिए उसी दिन तत्काल चिकित्सा जांच लें', as: 'ষ্ট্ৰ’ক বাদ দিবলৈ সেই দিনাই তৎক্ষণাৎ চিকিৎসা মূল্যায়ন লওক' },
  "Protect the open eye with lubricating eye drops and an eye shield at night": { hi: 'चिकनाई वाली बूंदों और रात को आई शील्ड से खुली आँख की रक्षा करें', as: 'লুব্ৰিকেটিং আই ড্ৰপ আৰু ৰাতি আই শ্বীল্ডৰে খোলা চকু সুৰক্ষিত কৰক' },
  "Early doctor-prescribed steroids improve Bell’s palsy recovery if started within 72h": { hi: '72 घंटे के भीतर शुरू किए गए डॉक्टर-निर्धारित स्टेरॉयड बेल्स पाल्सी सुधार में मदद करते हैं', as: '72 ঘণ্টাৰ ভিতৰত আৰম্ভ কৰা চিকিৎসকে দিয়া ষ্টেৰয়ডে বেলছ পালছি আৰোগ্যত সহায় কৰে' }

,
  /* 15 Viral fever */
  "Viral Fever": { hi: 'वायरल बुखार', as: 'ভাইৰেল জ্বৰ' },
  "Elevated temperature (> 100.4°F / 38°C) with body ache and fatigue.": { hi: 'बढ़ा हुआ तापमान (> 100.4°F / 38°C) शरीर दर्द और थकान के साथ।', as: 'বঢ়া উষ্ণতা (> 100.4°F / 38°C) গাৰ বিষ আৰু ক্লান্তিৰ সৈতে।' },
  "Warm flushed skin, generalized body ache, mild headache, and low appetite.": { hi: 'गर्म लाल त्वचा, पूरे शरीर में दर्द, हल्का सिर दर्द, और कम भूख।', as: 'গৰম ৰঙা ছাল, সমগ্ৰ শৰীৰত বিষ, সামান্য মূৰৰ বিষ, আৰু ভোক কম।' },
  "Seasonal viral respiratory infection": { hi: 'मौसमी वायरल श्वसन संक्रमण', as: 'ঋতুভিত্তিক ভাইৰেল শ্বাস সংক্ৰমণ' },
  "Flu / Influenza": { hi: 'फ़्लू / इन्फ़्लुएंज़ा', as: 'ফ্লু / ইনফ্লুৱেঞ্জা' },
  "Mild gastrointestinal viral bug": { hi: 'हल्का वायरल पेट संक्रमण', as: 'সামান্য ভাইৰেল পেটৰ বিসংগতি' },
  "Temperature >= 103°F (39.4°C) or fever > 3 days": { hi: 'तापमान >= 103°F (39.4°C) या 3 दिन से अधिक बुखार', as: 'উষ্ণতা >= 103°F (39.4°C) নাইবা 3 দিনতকৈ অধিক জ্বৰ' },
  "Stiff neck, confusion, rash, or breathing trouble": { hi: 'गर्दन अकड़न, भ्रम, दाना, या सांस लेने में कठिनाई', as: 'ডিঙি টান, বিভ্ৰান্তি, ৰেশ, নাইবা উশাহৰ কষ্ট' },
  "Fever in infants < 3 months": { hi: '3 महीने से छोटे शिशुओं में बुखार', as: '3 মাহৰ কম শিশুৰ জ্বৰ' },
  "Stay well hydrated with water, ORS, or clear soup": { hi: 'पानी, ORS या साफ़ सूप से अच्छी तरह हाइड्रेट रहें', as: 'পানী, ORS নাইবা পৰিষ্কাৰ ছ্যুপৰে ভালকৈ পানী খাওক' },
  "Wear light cotton clothes and rest in a cool room": { hi: 'हल्के सूती कपड़े पहनें और ठंडे कमरे में आराम करें', as: 'পাতল কপাহী কাপোৰ পিন্ধক আৰু ঠাণ্ডা কোঠাত জিৰণি লওক' },
  "Monitor temperature every 4–6 hours; consult a doctor before taking medicines": { hi: 'हर 4–6 घंटे तापमान देखें; दवा लेने से पहले डॉक्टर से सलाह लें', as: 'প্ৰতি 4–6 ঘণ্টাত উষ্ণতা চাওক; ঔষধ খোৱাৰ আগতে চিকিৎসকক সুধক' },

  /* 16 Dengue */
  "Dengue Warning Signs": { hi: 'डेंगू चेतावनी संकेत', as: 'ডেংগু সতৰ্কতা সংকেত' },
  "High fever with severe pain behind eyes, joint pain, or platelet drop.": { hi: 'तेज़ बुखार के साथ आँखों के पीछे गंभीर दर्द, जोड़ों में दर्द, या प्लेटलेट गिरावट।', as: 'তীব্ৰ জ্বৰৰ সৈতে চকুৰ পিছত তীব্ৰ বিষ, আঙুলি/গাঠিৰ বিষ, নাইবা প্লেটলেট কমা।' },
  "Sudden high fever, intense headache behind the eyes, severe bone/joint ache, and skin rash or nausea.": { hi: 'अचानक तेज़ बुखार, आँखों के पीछे तीव्र सिर दर्द, गंभीर हड्डी/जोड़ दर्द, और त्वचा दाना या मतली।', as: 'হঠাৎ তীব্ৰ জ্বৰ, চকুৰ পিছত তীব্ৰ মূৰৰ বিষ, তীব্ৰ হাড়/গাঠিৰ বিষ, আৰু ছালৰ ৰেশ নাইবা বমিভাৱ।' },
  "Dengue virus transmitted by Aedes mosquitoes": { hi: 'एडीज़ मच्छरों से फैला डेंगू वायरस', as: 'এডিছ মহৰ দ্বাৰা বিয়পা ডেংগু ভাইৰাছ' },
  "Secondary viral hemorrhagic phase around day 3–6": { hi: 'दिन 3–6 के आसपास द्वितीयक वायरल रक्तस्रावी चरण', as: 'দিন 3–6-ৰ আশেপাশে দ্বিতীয় ভাইৰেল ৰক্তস্ৰাৱী পৰ্যায়' },
  "Severe belly pain or persistent vomiting": { hi: 'पेट में गंभीर दर्द या लगातार उल्टी', as: 'পেটত তীব্ৰ বিষ নাইবা অনবৰত বমি' },
  "Bleeding gums/nose, blood in stool/vomit, or red skin spots": { hi: 'मसूड़ों/नाक से खून, मल/उल्टी में खून, या लाल त्वचा धब्बे', as: 'মসুণা/নাকৰ পৰা তেজ, পায়খানা/বমিত তেজ, নাইবা ৰঙা ছালৰ দাগ' },
  "Extreme weakness, cold hands, or rapid drop in platelets": { hi: 'अत्यधिक कमज़ोरी, ठंडे हाथ, या प्लेटलेट में तेज़ गिरावट', as: 'অতি দুৰ্বলতা, ঠাণ্ডা হাত, নাইবা প্লেটলেটৰ দ্ৰুত হ্ৰাস' },
  "Do NOT take ibuprofen, aspirin, or diclofenac (bleeding risk!)": { hi: 'आइबुप्रोफ़ेन, एस्पिरिन या डिक्लोफ़ेनाक न लें (रक्तस्राव का जोखिम!)', as: 'আইবুপ্ৰ’ফেন, এছপিৰিন নাইবা ডিক্ল’ফেনাক নাখাব (ৰক্তস্ৰাৱৰ বিপদ!)' },
  "Drink ORS and fluids consistently; track urine output": { hi: 'लगातार ORS और तरल पिएं; मूत्र आउटपुट नोट करें', as: 'নিয়মিতকৈ ORS আৰু তৰল খাওক; প্ৰস্ৰাবৰ পৰিমাণ মনত ৰাখক' },
  "Get CBC + Dengue NS1/IgM test as advised by a physician": { hi: 'चिकित्सक की सलाह अनुसार CBC + डेंगू NS1/IgM जांच कराएं', as: 'চিকিৎসকৰ পৰামৰ্শ অনুসৰি CBC + ডেংগু NS1/IgM পৰীক্ষা কৰাওক' },

  /* 17 Chills / malaria */
  "Chills & Shivering (Malaria/Infection)": { hi: 'ठंड लगना और कंपकंपी (मलेरिया/संक्रमण)', as: 'কঁপি আৰু কঁপনি (মেলেৰিয়া/সংক্ৰমণ)' },
  "Sudden rigors, teeth-chattering chills followed by fever spikes and sweating.": { hi: 'अचानक कंपकंपी, दांत किटकिटाने वाली ठंड, फिर बुखार बढ़ना और पसीना।', as: 'হঠাৎ কঁপনি, দাঁত কটকটোৱা ঠাণ্ডা, তাৰ পিছত জ্বৰ বঢ়া আৰু ঘাম।' },
  "Intense uncontrollable shivering despite blankets, followed by high fever and drenching sweats.": { hi: 'कंबल के बावजूद अनियंत्रित तीव्र कंपकंपी, फिर तेज़ बुखार और भीगता पसीना।', as: 'কম্বল থকা সত্ত্বেও অনিয়ন্ত্ৰিত তীব্ৰ কঁপনি, তাৰ পিছত তীব্ৰ জ্বৰ আৰু তিতা ঘাম।' },
  "Malaria or typhoid infection": { hi: 'मलेरिया या टाइफॉइड संक्रमण', as: 'মেলেৰিয়া নাইবা টাইফয়েড সংক্ৰমণ' },
  "Urinary tract infection (UTI) or kidney infection": { hi: 'मूत्र पथ संक्रमण (UTI) या गुर्दे का संक्रमण', as: 'মূত্ৰনলী সংক্ৰমণ (UTI) নাইবা বৃক্কৰ সংক্ৰমণ' },
  "Bacterial bloodstream infection": { hi: 'जीवाणु रक्त संक्रमण', as: 'জীৱাণু তেজৰ সংক্ৰমণ' },
  "Yellow eyes (jaundice) or dark tea-colored urine": { hi: 'पीली आँखें (पीलिया) या गहरे चाय-रंग का मूत्र', as: 'হালধীয়া চকু (পাণ্ডুৰোগ) নাইবা গাঢ় চাহ-ৰঙী প্ৰস্ৰাব' },
  "Confusion, extreme drowsiness, or low BP": { hi: 'भ्रम, अत्यधिक उनींदापन, या कम रक्तचाप', as: 'বিভ্ৰান্তি, অতি টোপনিভাৱ, নাইবা কম ৰক্তচাপ' },
  "Shaking chills with severe back/flank pain": { hi: 'कंपकंपी के साथ पीठ/पार्श्व में गंभीर दर्द', as: 'কঁপনিৰ সৈতে পিঠি/কঁকালত তীব্ৰ বিষ' },
  "Use a light blanket during chills — remove heavy layers once fever spikes": { hi: 'ठंड में हल्का कंबल लें — बुखार बढ़ने पर भारी परतें हटाएं', as: 'ঠাণ্ডাত পাতল কম্বল লওক — জ্বৰ বাঢ়িলে গধুৰ তৰপ আঁতৰাওক' },
  "Hydrate with ORS and water": { hi: 'ORS और पानी से हाइड्रेट रहें', as: 'ORS আৰু পানীৰে পানীৰ অভাৱ পূৰণ কৰক' },
  "Get blood smear / malaria antigen / urine evaluation promptly": { hi: 'तुरंत रक्त स्मीयर / मलेरिया एंटीजन / मूत्र जांच कराएं', as: 'তৎক্ষণাৎ তেজৰ স্মিয়াৰ / মেলেৰিয়া এন্টিজেন / প্ৰস্ৰাব পৰীক্ষা কৰাওক' },

  /* 18 Cough & cold */
  "Persistent Cough & Cold": { hi: 'लगातार खांसी और सर्दी', as: 'স্থায়ী কাহ আৰু চৰ্দি' },
  "Dry or mucus cough with sore throat, blocked nose, or mild wheeze.": { hi: 'गले में खराश, बंद नाक, या हल्की घरघराहट के साथ सूखी या बलगम वाली खांसी।', as: 'ডিঙিৰ বিষ, বন্ধ নাক, নাইবা সামান্য ঘূৰঘূৰণিৰ সৈতে শুকান নাইবা কফ যুক্ত কাহ।' },
  "Tickling throat irritation or chest congestion triggering coughing fits, especially at night.": { hi: 'गले में गुदगुदी या छाती में जमाव जो खांसी के दौरे लाए, ख़ासकर रात में।', as: 'ডিঙিত কিটকিটনি নাইবা বুকু বন্ধ যিয়ে কাহৰ আক্ৰমণ আনে, বিশেষকৈ ৰাতি।' },
  "Upper respiratory viral infection": { hi: 'ऊपरी श्वसन वायरल संक्रमण', as: 'ওপৰ শ্বাস ভাইৰেল সংক্ৰমণ' },
  "Post-nasal drip, allergies, or asthma": { hi: 'पोस्ट-नेज़ल ड्रिप, एलर्जी, या दमा', as: 'প’ষ্ট-নেজেল ড্ৰিপ, এলাৰ্জী, নাইবা হাঁপানি' },
  "Acid reflux or prolonged post-viral airway sensitivity": { hi: 'एसिड रिफ़्लक्स या वायरल के बाद लंबी श्वसन संवेदनशीलता', as: 'এছিড ৰিফ্লাক্স নাইবা ভাইৰেলৰ পিছত দীঘলীয়া শ্বাস সংবেদনশীলতা' },
  "Coughing up blood or rust-colored phlegm": { hi: 'खांसी में खून या जंग-रंग का बलगम', as: 'কাহত তেজ নাইবা জং-ৰঙী কফ' },
  "High fever, chest pain, or shortness of breath": { hi: 'तेज़ बुखार, सीने में दर्द, या सांस फूलना', as: 'তীব্ৰ জ্বৰ, বুকুৰ বিষ, নাইবা উশাহৰ কষ্ট' },
  "Cough lasting longer than 3 weeks or unexplained weight loss": { hi: '3 सप्ताह से अधिक खांसी या अस्पष्ट वज़न घटना', as: '3 সপ্তাহতকৈ অধিক কাহ নাইবা অস্পষ্ট ওজন হ্ৰাস' },
  "Sip warm water/honey-ginger (for >1 yr old) and inhale clean steam": { hi: 'गुनगुना पानी/शहद-अदरक (1 वर्ष से ऊपर) पिएं और साफ़ भाप लें', as: 'কুহুমীয়া পানী/মৌ-আদা (1 বছৰতকৈ ওপৰ) খাওক আৰু পৰিষ্কাৰ ভাপ লওক' },
  "Avoid smoke, dust, and cold drafts": { hi: 'धुएं, धूल और ठंडी हवा से बचें', as: 'ধোঁৱা, ধূলি আৰু ঠাণ্ডা বতাহ এৰাই চলক' },
  "Consult a doctor if cough lasts > 2–3 weeks or breathing feels tight": { hi: 'खांसी 2–3 सप्ताह से अधिक रहे या सांस तंग लगे तो डॉक्टर से मिलें', as: 'কাহ 2–3 সপ্তাহতকৈ অধিক থাকিলে নাইবা উশাহ টান লাগিলে চিকিৎসকক দেখুৱাওক' },

  /* 19 Sciatica */
  "Sciatica / Leg Nerve Pain": { hi: 'सायटिका / पैर की तंत्रिका दर्द', as: 'ছায়াটিকা / ভৰিৰ স্নায়ু বিষ' },
  "Sharp shooting pain radiating from lower back down one buttock and leg.": { hi: 'कमर से एक नितंब और पैर तक फैलता तेज़ चुभने वाला दर्द।', as: 'কঁকালৰ পৰা এটা নিতম্ব আৰু ভৰিলৈ বিয়পা তীব্ৰ খোচ মৰা বিষ।' },
  "Electric shock, burning, or shooting ache running down the back of one thigh into the calf or foot.": { hi: 'एक जांघ के पीछे से पिंडली या पैर तक जाने वाला बिजली का झटका, जलन, या चुभता दर्द।', as: 'এটা উৰুৰ পিছৰ পৰা পিণ্ডলী নাইবা ভৰিলৈ যোৱা বিজুলী শ্বক, জ্বলা, নাইবা খোচ মৰা বিষ।' },
  "Lumbar slipped/herniated disc pressing the sciatic nerve": { hi: 'सायटिक तंत्रिका दबाती कंबर की खिसकी/बाहर निकली डिस्क', as: 'ছায়াটিক স্নায়ুত চাপ দিয়া কঁকালৰ সৰকা/ওলাই যোৱা ডিস্ক' },
  "Piriformis muscle tightness": { hi: 'पिरिफ़ॉर्मिस मांसपेशी में कसाव', as: 'পিৰিফৰ্মিছ পেশী টান' },
  "Spinal canal narrowing (stenosis)": { hi: 'मेरु नली का संकरा होना (स्टेनोसिस)', as: 'মেৰুদণ্ড নলী ঠেক হোৱা (ষ্টেন’ছিছ)' },
  "New difficulty lifting the front of your foot (foot drop)": { hi: 'पैर के अगले हिस्से को उठाने में नई कठिनाई (फुट ड्रॉप)', as: 'ভৰিৰ আগফাল দাঙিবলৈ নতুন অসুবিধা (ফুট ড্ৰপ)' },
  'Numbness in groin/inner thighs ("saddle anesthesia")': { hi: 'कमर/भीतरी जांघों में सुन्नता ("सैडल एनेस्थीसिया")', as: 'কঁকাল/ভিতৰ উৰুত সুন ভাৱ ("ছেডল এনেছথেছিয়া")' },
  "Loss of bladder or bowel control (Cauda Equina emergency!)": { hi: 'मूत्राशय या मल नियंत्रण खोना (कौडा इक्वाइना आपातकाल!)', as: 'মূত্ৰাশয় নাইবা পায়খানা নিয়ন্ত্ৰণ হেৰুৱা (ক’ডা ইকুইনা জৰুৰী!)' },
  "Avoid heavy lifting and prolonged slouching": { hi: 'भारी उठाने और लंबे समय तक झुककर बैठने से बचें', as: 'গধুৰ তোলা আৰু দীঘলীয়া হাউলি বহা এৰাই চলক' },
  "Take gentle short walks rather than strict bed rest": { hi: 'पूरी तरह बिस्तर पर रहने के बजाय हल्की छोटी सैर करें', as: 'সম্পূৰ্ণ বিছনাত থকাৰ সলনি হালকা চমু খোজ কাঢ়ক' },
  "Seek emergency care immediately if bladder/bowel or groin numbness occurs": { hi: 'मूत्राशय/मल समस्या या कमर सुन्नता हो तो तुरंत आपातकालीन देखभाल लें', as: 'মূত্ৰাশয়/পায়খানা সমস্যা নাইবা কঁকাল সুন ভাৱ হ’লে তৎক্ষণাৎ জৰুৰীকালীন সেৱা লওক' },

  /* 20 Slipped disc */
  "Lower Back / Slipped Disc Pain": { hi: 'कमर दर्द / खिसकी डिस्क', as: 'কঁকালৰ বিষ / সৰকা ডিস্ক' },
  "Localized lumbar stiffness, spasm, or ache aggravated by bending.": { hi: 'झुकने से बढ़ने वाली स्थानीय कंबर अकड़न, ऐंठन या दर्द।', as: 'হাউলোতে বাঢ়া স্থানীয় কঁকাল টান, খামোচ নাইবা বিষ।' },
  "Deep ache or sudden muscle lock in the lower back when standing up, bending, or coughing.": { hi: 'उठते, झुकते या खांसते समय कमर में गहरा दर्द या अचानक मांसपेशी जकड़न।', as: 'থিয় হওতে, হাউলোতে নাইবা কাহোতে কঁকালত গভীৰ বিষ নাইবা হঠাৎ পেশী টান।' },
  "Lumbar muscle/ligament strain": { hi: 'कंबर की मांसपेशी/स्नायु खिंचाव', as: 'কঁকালৰ পেশী/স্নায়ু টান' },
  "Disc bulge from improper lifting or weak core": { hi: 'ग़लत तरीक़े से उठाने या कमज़ोर कोर से डिस्क उभार', as: 'অসঠিক তোলা নাইবা দুৰ্বল ক’ৰৰ পৰা ডিস্ক ওলোৱা' },
  "Prolonged sitting posture": { hi: 'लंबे समय तक बैठने की मुद्रा', as: 'দীঘলীয়া বহা ভংগী' },
  "Leg weakness, foot drop, or numbness": { hi: 'पैर कमज़ोरी, फुट ड्रॉप, या सुन्नता', as: 'ভৰি দুৰ্বলতা, ফুট ড্ৰপ, নাইবা সুন ভাৱ' },
  "Pain following a fall or traffic accident": { hi: 'गिरने या सड़क दुर्घटना के बाद दर्द', as: 'পৰি যোৱা নাইবা পথ দুৰ্ঘটনাৰ পিছত বিষ' },
  "Fever, unexplained weight loss, or bladder changes": { hi: 'बुखार, अस्पष्ट वज़न घटना, या मूत्राशय बदलाव', as: 'জ্বৰ, অস্পষ্ট ওজন হ্ৰাস, নাইবা মূত্ৰাশয় পৰিৱৰ্তন' },
  "Use gentle heat or ice packs for 15–20 minutes": { hi: '15–20 मिनट हल्की गर्मी या बर्फ़ पैक लगाएं', as: '15–20 মিনিট হালকা গৰম নাইবা বৰফ পেক দিয়ক' },
  "Keep gently active with short flat walks": { hi: 'छोटी समतल सैर से हल्के सक्रिय रहें', as: 'চমু সমতল খোজৰে হালকাকৈ সক্ৰিয় থাকক' },
  "Sleep on your side with a pillow between your knees": { hi: 'घुटनों के बीच तकिया रखकर करवट सोएं', as: 'আঁঠুৰ মাজত গাৰু লৈ কাষত শুওক' },

  /* 21 Neck pain radiating */
  "Neck Pain Radiating to Arm": { hi: 'गर्दन का दर्द हाथ तक फैलना', as: 'ডিঙিৰ বিষ হাতলৈ বিয়পা' },
  "Cervical neck stiffness sending tingling, ache, or weakness into shoulder/fingers.": { hi: 'गर्दन की अकड़न जो कंधे/उंगलियों में झुनझुनी, दर्द या कमज़ोरी भेजे।', as: 'ডিঙিৰ টানে কান্ধ/আঙুলিলৈ চিৰচিৰণি, বিষ নাইবা দুৰ্বলতা পঠায়।' },
  "Stiff sore neck paired with aching or tingling along the shoulder blade, upper arm, or fingertips.": { hi: 'अकड़ी दुखती गर्दन के साथ कंधे के ब्लेड, ऊपरी बाह या उंगलियों के सिरों तक दर्ददार झुनझुनी।', as: 'টান কৰা ডিঙিৰ সৈতে কান্ধৰ ব্লেড, ওপৰ বাহু নাইবা আঙুলিৰ আগলৈ বিষ আৰু চিৰচিৰণি।' },
  "Cervical disc bulge (radiculopathy)": { hi: 'गर्दन डिस्क उभार (रेडिकुलोपैथी)', as: 'ডিঙিৰ ডিস্ক ওলোৱা (ৰেডিকুল’পেথী)' },
  "Tech-neck posture strain": { hi: 'टेक-नेक मुद्रा तनाव', as: 'টেক-নেক ভংগী চাপ' },
  "Cervical spondylosis": { hi: 'गर्दन स्पॉन्डिलोसिस', as: 'ডিঙি স্পণ্ডাইল’ছিছ' },
  "Weak grip, dropping objects, or unsteady walking": { hi: 'कमज़ोर पकड़, चीज़ें गिरना, या अस्थिर चाल', as: 'দুৰ্বল খামোচ, বস্তু পৰি যোৱা, নাইবা অস্থিৰ খোজ' },
  "Stiff neck WITH high fever (meningitis risk)": { hi: 'तेज़ बुखार के साथ गर्दन अकड़न (मेनिन्जाइटिस का जोखिम)', as: 'তীব্ৰ জ্বৰৰ সৈতে ডিঙি টান (মেনিনজাইটিছৰ বিপদ)' },
  "Left-arm ache with chest tightness/sweating (heart risk)": { hi: 'छाती कसाव/पसीने के साथ बाएं हाथ का दर्द (हृदय जोखिम)', as: 'বুকু টান/ঘামৰ সৈতে বাওঁ হাতৰ বিষ (হৃদযন্ত্ৰৰ বিপদ)' },
  "Raise screens to eye level and avoid cradling phone with shoulder": { hi: 'स्क्रीन आँखों के स्तर तक उठाएं और कंधे से फ़ोन न दबाएं', as: 'স্ক্ৰীণ চকুৰ সমানলৈ দাঙক আৰু কান্ধৰে ফোন ধৰি নৰাখিব' },
  "Apply gentle warmth to tight neck muscles": { hi: 'तंग गर्दन की मांसपेशियों पर हल्की गर्मी लगाएं', as: 'টান ডিঙিৰ পেশীত হালকা গৰম দিয়ক' },
  "See a doctor/physiotherapist if arm tingling or weakness persists": { hi: 'हाथ में झुनझुनी/कमज़ोरी बनी रहे तो डॉक्टर/फ़िज़ियोथेरेपिस्ट को दिखाएं', as: 'হাতত চিৰচিৰণি/দুৰ্বলতা থাকিলে চিকিৎসক/ফিজিওথেৰাপিষ্টক দেখুৱাওক' },

  /* 22 Burning feet */
  "Burning Feet (Neuropathy)": { hi: 'जलते पैर (न्यूरोपैथी)', as: 'জ্বলা ভৰি (স্নায়ুৰোগ)' },
  "Hot, burning, or prickling discomfort in both soles, worse at night.": { hi: 'दोनों तलवों में गर्म, जलन या चुभन वाली तकलीफ़, रात में बदतर।', as: 'দুয়ো তলুৱাত গৰম, জ্বলা নাইবা চিৰচিৰণি যুক্ত অস্বস্তি, ৰাতি বেছি।' },
  "Soles of the feet feel unusually hot, tingling, or hypersensitive to bedsheets at night.": { hi: 'तलवे असामान्य रूप से गर्म, झुनझुनी, या रात में बिस्तर की चादर के प्रति अति-संवेदनशील लगते हैं।', as: 'তলুৱা অস্বাভাৱিক গৰম, চিৰচিৰণি, নাইবা ৰাতি বিছনাৰ কাপোৰৰ প্ৰতি অতি সংবেদনশীল লাগে।' },
  "Diabetic peripheral neuropathy": { hi: 'मधुमेह परिधीय न्यूरोपैथी', as: 'ডায়েবেটিক পেৰিফেৰেল স্নায়ুৰোগ' },
  "Vitamin B12 or B6 deficiency": { hi: 'विटामिन B12 या B6 की कमी', as: 'ভিটামিন B12 নাইবা B6-ৰ অভাৱ' },
  "Hypothyroidism or kidney issues": { hi: 'हाइपोथायरॉइडिज़्म या गुर्दे की समस्या', as: 'হাইপ’থাইৰয়েডিজম নাইবা বৃক্কৰ সমস্যা' },
  "Foot ulcers, unnoticed cuts, or color changes": { hi: 'पैर के घाव, अनदेखे कट, या रंग बदलाव', as: 'ভৰিৰ ঘা, নেদেখা কাট, নাইবা ৰং পৰিৱৰ্তন' },
  "Rapidly ascending weakness in both legs": { hi: 'दोनों पैरों में तेज़ी से बढ़ती कमज़ोरी', as: 'দুয়ো ভৰিত দ্ৰুতভাৱে বঢ়া দুৰ্বলতা' },
  "Loss of balance when eyes are closed": { hi: 'आँखें बंद करने पर संतुलन खोना', as: 'চকু বন্ধ কৰিলে ভাৰসাম্য হেৰুৱা' },
  "Check fasting blood sugar, HbA1c, and Vitamin B12 levels": { hi: 'खाली पेट रक्त शर्करा, HbA1c, और विटामिन B12 स्तर जांचें', as: 'খালি পেটৰ তেজৰ চেনি, HbA1c, আৰু ভিটামিন B12 স্তৰ পৰীক্ষা কৰক' },
  "Inspect feet daily for blisters/cuts and wear cushioned footwear": { hi: 'छाले/कट के लिए रोज़ पैर देखें और मुलायम जूते पहनें', as: 'ফোহা/কাটৰ বাবে প্ৰতিদিন ভৰি চাওক আৰু কোমল জোতা পিন্ধক' },
  "Avoid soaking numb feet in very hot water (burn risk)": { hi: 'सुन्न पैरों को बहुत गर्म पानी में न भिगोएं (जलने का जोखिम)', as: 'সুন ভৰি অতি গৰম পানীত নতিয়াব (জ্বলি যোৱাৰ বিপদ)' },

  /* 23 BP symptoms */
  "High/Low Blood Pressure Symptoms": { hi: 'उच्च/निम्न रक्तचाप लक्षण', as: 'উচ্চ/নিম্ন ৰক্তচাপৰ লক্ষণ' },
  "Headache/flushing from BP spikes or lightheadedness from low BP.": { hi: 'BP बढ़ने से सिर दर्द/लालिमा या कम BP से चक्कर जैसे हल्कापन।', as: 'BP বাঢ়িলে মূৰৰ বিষ/লালিমা নাইবা কম BP-ত মূৰ ঘূৰা ভাৱ।' },
  "Back-of-head throbbing, nosebleed, or chest unease with high BP; wooziness and blurry vision with low BP.": { hi: 'उच्च BP के साथ सिर के पिछले हिस्से में धड़कन, नाक से खून, या छाती बेचैनी; कम BP के साथ चक्कर और धुंधली दृष्टि।', as: 'উচ্চ BP-ৰ সৈতে মূৰৰ পিছফালে ধপধপনি, নাকৰ পৰা তেজ, নাইবা বুকু অস্বস্তি; কম BP-ৰ সৈতে মূৰ ঘূৰা আৰু ধোঁৱা দৃষ্টি।' },
  "Skipped BP medication or high salt/stress": { hi: 'BP दवा छूटना या अधिक नमक/तनाव', as: 'BP ঔষধ বাদ নাইবা বেছি নিমখ/চাপ' },
  "Dehydration or excess BP dose causing low BP": { hi: 'निर्जलीकरण या BP दवा की अधिक मात्रा से कम BP', as: 'পানীশূন্যতা নাইবা BP ঔষধৰ অতিরিক্ত মাত্ৰাই কম BP কৰে' },
  "Hypertensive urgency (>= 180/120 mmHg)": { hi: 'उच्च रक्तचाप तात्कालिकता (>= 180/120 mmHg)', as: 'উচ্চ ৰক্তচাপ জৰুৰীতা (>= 180/120 mmHg)' },
  "BP >= 180/120 mmHg with chest pain, breathlessness, or vision/speech change": { hi: 'BP >= 180/120 mmHg के साथ सीने में दर्द, सांस फूलना, या दृष्टि/बोलने में बदलाव', as: 'BP >= 180/120 mmHg-ৰ সৈতে বুকুৰ বিষ, উশাহৰ কষ্ট, নাইবা দৃষ্টি/কথা পৰিৱৰ্তন' },
  "Fainting or cold clammy skin": { hi: 'बेहोशी या ठंडी चिपचिपी त्वचा', as: 'অজ্ঞান নাইবা ঠাণ্ডা আঠা-আঠা ছাল' },
  "Severe headache in pregnancy (preeclampsia risk)": { hi: 'गर्भावस्था में गंभीर सिर दर्द (प्री-एक्लेम्पसिया का जोखिम)', as: 'গৰ্ভাৱস্থাত তীব্ৰ মূৰৰ বিষ (প্ৰি-এক্লেম্পছিয়াৰ বিপদ)' },
  "Sit quietly for 5 minutes and take two accurate BP readings": { hi: '5 मिनट शांति से बैठें और दो सही BP रीडिंग लें', as: '5 মিনিট শান্তভাৱে বহক আৰু দুটা সঠিক BP ৰিডিং লওক' },
  "Do not double-dose missed BP pills without advice": { hi: 'सलाह के बिना छूटी BP गोली की दोहरी मात्रा न लें', as: 'পৰামৰ্শ নোহোৱাকৈ বাদ পৰা BP বড়ি দুগুণ নাখাব' },
  "Seek emergency care if BP >= 180/120 with symptoms": { hi: 'BP >= 180/120 के साथ लक्षण हों तो आपातकालीन देखभाल लें', as: 'BP >= 180/120-ৰ সৈতে লক্ষণ থাকিলে জৰুৰীকালীন সেৱা লওক' },

  /* 24 Low blood sugar */
  "Low Blood Sugar (Sweating/Shaking)": { hi: 'कम रक्त शर्करा (पसीना/कंपकंपी)', as: 'তেজৰ চেনি কম (ঘাম/কম্পন)' },
  "Sudden cold sweat, trembling, fast pulse, hunger, or confusion (< 70 mg/dL).": { hi: 'अचानक ठंडा पसीना, कंपकंपी, तेज़ नाड़ी, भूख, या भ्रम (< 70 mg/dL)।', as: 'হঠাৎ ঠাণ্ডা ঘাম, কম্পন, দ্ৰুত নাড়ী, ভোক, নাইবা বিভ্ৰান্তি (< 70 mg/dL)।' },
  "Sudden shakiness, clammy sweat, racing heartbeat, irritability, or brain fog.": { hi: 'अचानक कंपकंपी, चिपचिपा पसीना, तेज़ धड़कन, चिड़चिड़ापन, या दिमाग़ी धुंध।', as: 'হঠাৎ কম্পন, আঠা-আঠা ঘাম, দ্ৰুত ধপধপনি, খিংখিঙীয়া ভাৱ, নাইবা মনৰ কুঁৱলী।' },
  "Delayed meal after diabetes insulin/sulfonylurea": { hi: 'मधुमेह इंसुलिन/सल्फ़ोनिलयूरिया के बाद भोजन में देरी', as: 'ডায়েবেটিছ ইনছুলিন/ছালফ’নিলইউৰিয়াৰ পিছত খাদ্যত পলম' },
  "Intense unaccustomed exercise": { hi: 'असामान्य तीव्र व्यायाम', as: 'অভ্যস্ত নোহোৱা তীব্ৰ ব্যায়াম' },
  "Alcohol on an empty stomach": { hi: 'खाली पेट शराब', as: 'খালি পেটত মদ' },
  "Confusion, slurred speech, or drowsiness": { hi: 'भ्रम, अस्पष्ट बोलना, या उनींदापन', as: 'বিভ্ৰান্তি, অস্পষ্ট কথা, নাইবা টোপনিভাৱ' },
  "Seizure or unconsciousness (NEVER put food/drink in mouth if unconscious!)": { hi: 'दौरा या बेहोशी (बेहोश हो तो मुंह में खाना/पेय कभी न डालें!)', as: 'খিঁচুনি নাইবা অচেতনতা (অচেতন হ’লে মুখত খাদ্য/পানীয় কেতিয়াও নিদিব!)' },
  "Repeated drops below 54 mg/dL": { hi: '54 mg/dL से नीचे बार-बार गिरावट', as: '54 mg/dL-ৰ তলত বাৰে বাৰে হ্ৰাস' },
  "If awake & able to swallow: take 15g fast carbs (3 tsp glucose/sugar in water or 1/2 glass juice)": { hi: 'यदि जागे हुए हैं और निगल सकते हैं: 15g तेज़ कार्ब लें (3 चम्मच ग्लूकोज़/चीनी पानी में या 1/2 गिलास रस)', as: 'যদি সজাগ আৰু গিলিব পাৰে: 15g দ্ৰুত কাৰ্ব লওক (পানীত 3 চামুচ গ্লুক’জ/চেনি নাইবা 1/2 গিলাছ ৰস)' },
  "Re-check blood sugar after 15 minutes (15-15 rule)": { hi: '15 मिनट बाद रक्त शर्करा फिर जांचें (15-15 नियम)', as: '15 মিনিটৰ পিছত তেজৰ চেনি আকৌ পৰীক্ষা কৰক (15-15 নিয়ম)' },
  "If drowsy/unconscious, call 108 immediately": { hi: 'यदि उनींदा/बेहोश हैं, तो तुरंत 108 पर कॉल करें', as: 'যদি টোপনিভাৱ/অচেতন, তৎক্ষণাৎ 108-ত কল কৰক' },

  /* 25 Dizziness on standing */
  "Dizziness on Standing": { hi: 'खड़े होने पर चक्कर', as: 'থিয় হ’লে মূৰ ঘূৰণি' },
  "Brief lightheadedness or darkened vision right after standing up.": { hi: 'उठते ही संक्षिप्त हल्का चक्कर या धुंधली दृष्टि।', as: 'থিয় হোৱাৰ লগে লগে চমু মূৰ ঘূৰা ভাৱ নাইবা আন্ধাৰ দৃষ্টি।' },
  "A 5–30 second wave of wooziness or greying vision when rising quickly from bed or a chair.": { hi: 'बिस्तर या कुर्सी से तेज़ी से उठने पर 5–30 सेकंड का चक्कर या धुंधली दृष्टि की लहर।', as: 'বিছনা নাইবা চকীৰ পৰা দ্ৰুত উঠিলে 5–30 ছেকেণ্ডৰ মূৰ ঘূৰা নাইবা ধোঁৱা দৃষ্টিৰ ঢৌ।' },
  "Orthostatic hypotension (temporary BP drop)": { hi: 'ऑर्थोस्टैटिक हाइपोटेंशन (अस्थायी BP गिरावट)', as: 'অৰ্থ’ষ্টেটিক হাইপ’টেনশ্যন (অস্থায়ী BP হ্ৰাস)' },
  "Dehydration or anemia (low hemoglobin)": { hi: 'निर्जलीकरण या एनीमिया (कम हीमोग्लोबिन)', as: 'পানীশূন্যতা নাইবা এনিমিয়া (হিম’গ্ল’বিন কম)' },
  "Blood pressure or prostate medications": { hi: 'रक्तचाप या प्रोस्टेट दवाएं', as: 'ৰক্তচাপ নাইবা প্ৰষ্টেট ঔষধ' },
  "Leads to fainting or falls": { hi: 'बेहोशी या गिरने की ओर ले जाए', as: 'অজ্ঞান নাইবা পৰি যোৱালৈ লৈ যায়' },
  "Accompanied by chest pain or black tarry stools": { hi: 'सीने के दर्द या काले तार जैसे मल के साथ', as: 'বুকুৰ বিষ নাইবা ক’লা টাৰৰ দৰে পায়খানাৰ সৈতে' },
  "Persists continuously while seated": { hi: 'बैठे रहने पर भी लगातार बना रहे', as: 'বহি থাকোতেও অনবৰত থাকে' },
  "Sit on the edge of the bed for 30 seconds before standing": { hi: 'खड़े होने से पहले बिस्तर के किनारे 30 सेकंड बैठें', as: 'থিয় হোৱাৰ আগতে বিছনাৰ কাষত 30 ছেকেণ্ড বহক' },
  "Drink adequate water/ORS throughout the day": { hi: 'पूरे दिन पर्याप्त पानी/ORS पिएं', as: 'দিনটোত পৰ্যাপ্ত পানী/ORS খাওক' },
  "Check hemoglobin and standing vs sitting BP if frequent": { hi: 'बार-बार हो तो हीमोग्लोबिन और खड़े बनाम बैठे BP जांचें', as: 'বাৰে বাৰে হ’লে হিম’গ্ল’বিন আৰু থিয় বনাম বহি BP পৰীক্ষা কৰক' },

  /* 26 Insomnia */
  "Insomnia & Chronic Fatigue": { hi: 'अनिद्रा और पुरानी थकान', as: 'অনিদ্ৰা আৰু পুৰণি ক্লান্তি' },
  "Difficulty falling/staying asleep and daytime exhaustion or low focus.": { hi: 'सोने/बने रहने में कठिनाई और दिन में थकान या कम ध्यान।', as: 'শুবলৈ/শুই থাকিবলৈ অসুবিধা আৰু দিনত ক্লান্তি নাইবা মনোযোগ কম।' },
  "Lying awake with a racing mind, waking unrefreshed, and feeling heavy daytime tiredness.": { hi: 'मन दौड़ता हुआ जागे रहना, बिना ताज़गी के उठना, और दिन में भारी थकान महसूस करना।', as: 'দৌৰা মনৰে সজাগ থকা, সতেজ নোহোৱাকৈ উঠা, আৰু দিনত গধুৰ ক্লান্তি অনুভৱ কৰা।' },
  "Irregular sleep timing and late-night screens": { hi: 'अनियमित नींद समय और देर रात स्क्रीन', as: 'অনিয়মিত টোপনি সময় আৰু দেৰি ৰাতিৰ স্ক্ৰীণ' },
  "Sleep apnea (loud snoring + daytime sleepiness)": { hi: 'स्लीप एपनिया (तेज़ खर्राटे + दिन में उनींदापन)', as: 'ছ্লিপ এপনিয়া (ডাঙৰ হোঁহোৱনি + দিনত টোপনিভাৱ)' },
  "Anemia, thyroid disorder, Vitamin D/B12 deficiency, or stress": { hi: 'एनीमिया, थायरॉइड विकार, विटामिन D/B12 कमी, या तनाव', as: 'এনিমিয়া, থাইৰয়েড বিকাৰ, ভিটামিন D/B12-ৰ অভাৱ, নাইবা চাপ' },
  "Witnessed breathing pauses during sleep": { hi: 'नींद के दौरान सांस रुकते देखना', as: 'টোপনিৰ সময়ত উশাহ বন্ধ হোৱা দেখা' },
  "Severe unintended weight change or persistent sadness": { hi: 'अनचाहा गंभीर वज़न बदलाव या लगातार उदासी', as: 'অনিচ্ছাকৃত তীব্ৰ ওজন পৰিৱৰ্তন নাইবা স্থায়ী দুখ' },
  "Falling asleep unintentionally while driving": { hi: 'गाड़ी चलाते समय अनजाने में सो जाना', as: 'গাড়ী চলাই থাকোতে অনিচ্ছাকৃতভাৱে টোপনি যোৱা' },
  "Fix a consistent wake-up time and keep screens off 45 mins before bed": { hi: 'नियमित जागने का समय तय करें और सोने से 45 मिनट पहले स्क्रीन बंद करें', as: 'নিয়মীয়া উঠা সময় ঠিক কৰক আৰু শোৱাৰ 45 মিনিট আগতে স্ক্ৰীণ বন্ধ কৰক' },
  "Avoid caffeine after 2 PM": { hi: 'दोपहर 2 बजे के बाद कैफ़ीन से बचें', as: 'দুপৰীয়া 2 বজাৰ পিছত কেফেইন এৰাই চলক' },
  "Ask a doctor to screen Hemoglobin, TSH, B12, and Vitamin D if fatigue > 3 weeks": { hi: 'थकान 3 सप्ताह से अधिक हो तो डॉक्टर से हीमोग्लोबिन, TSH, B12 और विटामिन D जांच कराएं', as: 'ক্লান্তি 3 সপ্তাহতকৈ অধিক হ’লে চিকিৎসকৰ পৰা হিম’গ্ল’বিন, TSH, B12 আৰু ভিটামিন D পৰীক্ষা কৰাওক' },

  /* 27 Acidity */
  "Acidity / Severe Stomach Pain": { hi: 'एसिडिटी / गंभीर पेट दर्द', as: 'এছিডিটি / তীব্ৰ পেটৰ বিষ' },
  "Burning upper belly/heartburn, bloating, or cramping abdominal pain.": { hi: 'ऊपरी पेट में जलन/सीने की जलन, पेट फूलना, या ऐंठन वाला पेट दर्द।', as: 'ওপৰ পেটত জ্বলা/বুকু জ্বলা, পেট ফুলা, নাইবা খামোচ মৰা পেটৰ বিষ।' },
  "Sour burning rising behind the breastbone after meals, or sharp/cramping belly tenderness.": { hi: 'भोजन के बाद छाती के पीछे उठती खट्टी जलन, या तेज़/ऐंठन वाला पेट दर्द।', as: 'খাৱাৰ পিছত বুকুৰ পিছত উঠা টেঙা জ্বলা, নাইবা তীব্ৰ/খামোচ মৰা পেটৰ লেহেমীয়া বিষ।' },
  "Acid reflux (GERD) or gastritis": { hi: 'एसिड रिफ़्लक्स (GERD) या गैस्ट्राइटिस', as: 'এছিড ৰিফ্লাক্স (GERD) নাইবা গেষ্ট্ৰাইটিছ' },
  "Spicy/late meals or painkiller (NSAID) irritation": { hi: 'मसालेदार/देर का भोजन या दर्दनिवारक (NSAID) जलन', as: 'জলা/দেৰিৰ খাদ্য নাইবা বিষৰ ঔষধ (NSAID)ৰ বিৰক্তি' },
  "Gallstones, ulcer, or appendicitis (if sharp right-lower pain)": { hi: 'पित्त पथरी, अल्सर, या अपेंडिसाइटिस (यदि दाएं-निचले हिस्से में तेज़ दर्द हो)', as: 'পিত্ত পাথৰ, আলছাৰ, নাইবা এপেণ্ডিছাইটিছ (যদি সোঁ-তলত তীব্ৰ বিষ হয়)' },
  "Pain in upper chest/jaw with sweating (rule out heart attack!)": { hi: 'पसीने के साथ ऊपरी छाती/जबड़े में दर्द (दिल के दौरे की जाँच करें!)', as: 'ঘামৰ সৈতে ওপৰ বুকু/হনুত বিষ (হাৰ্ট এটেক বাদ দিয়ক!)' },
  "Sharp right-lower belly pain with fever": { hi: 'बुखार के साथ दाएं-निचले पेट में तेज़ दर्द', as: 'জ্বৰৰ সৈতে সোঁ-তল পেটত তীব্ৰ বিষ' },
  "Vomiting blood or black/bloody stools": { hi: 'खून की उल्टी या काला/खून भरा मल', as: 'তেজৰ বমি নাইবা ক’লা/তেজযুক্ত পায়খানা' },
  "Stay upright for 2–3 hours after eating": { hi: 'खाने के बाद 2–3 घंटे सीधे बैठे रहें', as: 'খাৱাৰ পিছত 2–3 ঘণ্টা পোনে বহি থাকক' },
  "Eat smaller, blander meals and avoid excess tea/coffee/fried food": { hi: 'छोटे, हल्के भोजन खाएं और अधिक चाय/कॉफ़ी/तला भोजन से बचें', as: 'সৰু, হালকা খাদ্য খাওক আৰু বেছি চাহ/কফি/ভজা খাদ্য এৰাই চলক' },
  "Seek urgent care for severe localized pain, fever, or vomiting": { hi: 'गंभीर स्थानीय दर्द, बुखार या उल्टी हो तो तत्काल देखभाल लें', as: 'তীব্ৰ স্থানীয় বিষ, জ্বৰ নাইবা বমি হ’লে তৎক্ষণাৎ সেৱা লওক' },

  /* 28 Dehydration */
  "Dehydration & Vomiting": { hi: 'निर्जलीकरण और उल्टी', as: 'পানীশূন্যতা আৰু বমি' },
  "Repeated vomiting or loose motions with dry mouth, dark urine, or weakness.": { hi: 'बार-बार उल्टी या दस्त के साथ सूखा मुंह, गहरा मूत्र, या कमज़ोरी।', as: 'বাৰে বাৰে বমি নাইবা গা-ঢিলাৰ সৈতে শুকান মুখ, গাঢ় প্ৰস্ৰাব, নাইবা দুৰ্বলতা।' },
  "Dry tongue, sunken tired eyes, dizziness on standing, and inability to keep large drinks down.": { hi: 'सूखी जीभ, धंसी थकी आँखें, खड़े होने पर चक्कर, और बड़े घूंट न रख पाना।', as: 'শুকান জিভা, সোমাই যোৱা ক্লান্ত চকু, থিয় হ’লে মূৰ ঘূৰা, আৰু ডাঙৰ ঢোক ৰাখিব নোৱাৰা।' },
  "Acute gastroenteritis / food poisoning": { hi: 'तीव्र गैस्ट्रोएंटेराइटिस / खाद्य विषाक्तता', as: 'তীব্ৰ গেষ্ট্ৰ’এণ্টেৰাইটিছ / খাদ্য বিষক্ৰিয়া' },
  "Heat exhaustion": { hi: 'गर्मी से थकान', as: 'গৰমত ক্লান্তি' },
  "Migraine or severe infection": { hi: 'माइग्रेन या गंभीर संक्रमण', as: 'মাইগ্ৰেইন নাইবা তীব্ৰ সংক্ৰমণ' },
  "No urine for > 8 hours or very dark urine": { hi: '8 घंटे से अधिक मूत्र न होना या बहुत गहरा मूत्र', as: '8 ঘণ্টাতকৈ অধিক প্ৰস্ৰাব নোহোৱা নাইবা অতি গাঢ় প্ৰস্ৰাব' },
  "Unable to keep even small sips of ORS down for 12+ hours": { hi: '12+ घंटों तक ORS के छोटे घूंट भी न रख पाना', as: '12+ ঘণ্টা ORS-ৰ সৰু ঢোকো ৰাখিব নোৱাৰা' },
  "Blood in vomit/stool, high fever, or confusion": { hi: 'उल्टी/मल में खून, तेज़ बुखार, या भ्रम', as: 'বমি/পায়খানাত তেজ, তীব্ৰ জ্বৰ, নাইবা বিভ্ৰান্তি' },
  "Take small frequent sips of WHO ORS (1–2 teaspoons every 5 mins)": { hi: 'WHO ORS के छोटे-छोटे घूंट लें (हर 5 मिनट में 1–2 चम्मच)', as: 'WHO ORS-ৰ সৰু সৰু ঢোক লওক (প্ৰতি 5 মিনিটত 1–2 চামুচ)' },
  "Avoid sugary sodas, milk, and heavy food until vomiting settles": { hi: 'उल्टी शांत होने तक मीठे सोडा, दूध और भारी भोजन से बचें', as: 'বমি শান্ত নোহোৱালৈকে মিঠা ছ’ডা, গাখীৰ আৰু গধুৰ খাদ্য এৰাই চলক' },
  "Seek medical care for IV fluids if ORS cannot be kept down": { hi: 'ORS न टिक सके तो IV तरल के लिए चिकित्सा देखभाल लें', as: 'ORS ৰাখিব নোৱাৰিলে IV তৰলৰ বাবে চিকিৎসা সেৱা লওক' },

  /* ── Dynamic module fragments (SOS, demo guard, consent, loop triage) ── */
  "Trigger SOS alert (or cancel to dial 108 directly)?": { hi: 'SOS अलर्ट भेजें (या रद्द करके सीधे 108 पर कॉल करें)?', as: 'SOS সতৰ্কতা পঠাম নে (নাইবা বাতিল কৰি প্ৰত্যক্ষ 108-ত কল কৰিম)?' },
  "Emergency alert was not sent.": { hi: 'आपातकालीन अलर्ट नहीं भेजा गया।', as: 'জৰুৰীকালীন সতৰ্কতা পঠোৱা নগ’ল।' },
  "You Are Offline": { hi: 'आप ऑफ़लाइन हैं', as: 'আপুনি অফলাইন' },
  "Internet connection lost — SMS fallback activated": { hi: 'इंटरनेट कनेक्शन टूटा — SMS विकल्प चालू है', as: 'ইণ্টাৰনেট সংযোগ বিচ্ছিন্ন — SMS বিকল্প চালু হৈছে' },
  "Location:": { hi: 'स्थान:', as: 'অৱস্থান:' },
  "Hospital:": { hi: 'अस्पताल:', as: 'চিকিৎসালয়:' },
  "Alert number:": { hi: 'अलर्ट नंबर:', as: 'সতৰ্কতা নম্বৰ:' },
  "Send Emergency SMS to": { hi: 'आपातकालीन SMS भेजें', as: 'জৰুৰীকালীন SMS পঠাওক' },
  "Call 108 (National Emergency)": { hi: '108 पर कॉल करें (राष्ट्रीय आपातकाल)', as: '108-ত কল কৰক (ৰাষ্ট্ৰীয় জৰুৰীকাল)' },
  "Nearest Hospital": { hi: 'निकटतम अस्पताल', as: 'ওচৰৰ চিকিৎসালয়' },
  "Call 108 or Set Location": { hi: '108 पर कॉल करें या स्थान सेट करें', as: '108-ত কল কৰক নাইবা অৱস্থান ঠিক কৰক' },
  "Location not set in app": { hi: 'ऐप में स्थान सेट नहीं है', as: 'এপত অৱস্থান ঠিক কৰা নাই' },
  "Location not captured yet": { hi: 'अभी स्थान दर्ज नहीं हुआ', as: 'এতিয়াও অৱস্থান লোৱা নাই' },
  "Emergency Services": { hi: 'आपातकालीन सेवाएं', as: 'জৰুৰীকালীন সেৱাসমূহ' },
  "Registered Contact": { hi: 'पंजीकृत संपर्क', as: 'পঞ্জীকৃত যোগাযোগ' },
  "SOS-ACTIVE": { hi: 'SOS-सक्रिय', as: 'SOS-সক্ৰিয়' },
  "SOS logged for": { hi: 'SOS दर्ज किया गया', as: 'SOS লিপিবদ্ধ হ’ল' },
  "Emergency error:": { hi: 'आपातकालीन त्रुटि:', as: 'জৰুৰীকালীন ত্ৰুটি:' },
  "Preparing Emergency SOS...": { hi: 'आपातकालीन SOS तैयार हो रहा है...', as: 'জৰুৰীকালীন SOS প্ৰস্তুত হৈছে...' },
  "Logging SOS alert and generating your emergency contact SMS & 108 links.": { hi: 'SOS अलर्ट दर्ज हो रहा है और आपके आपातकालीन संपर्क SMS व 108 लिंक बन रहे हैं।', as: 'SOS সতৰ্কতা লিপিবদ্ধ হৈছে আৰু আপোনাৰ জৰুৰীকালীন যোগাযোগ SMS আৰু 108 লিংক প্ৰস্তুত হৈছে।' },
  "Direct national 108 dispatch is a future milestone pending official authorization; alerting your registered emergency contact and providing direct 108 dial.": { hi: 'सीधा राष्ट्रीय 108 डिस्पैच आधिकारिक अनुमति के बाद की योजना है; आपके पंजीकृत आपातकालीन संपर्क को अलर्ट किया जा रहा है और सीधा 108 डायल उपलब्ध है।', as: 'প্ৰত্যক্ষ ৰাষ্ট্ৰীয় 108 ডিছপেচ আনুষ্ঠানিক অনুমতিৰ পিছৰ পদক্ষেপ; আপোনাৰ পঞ্জীকৃত জৰুৰীকালীন যোগাযোগক সতৰ্ক কৰা হৈছে আৰু প্ৰত্যক্ষ 108 ডায়েল উপলব্ধ।' },
  "Use Direct 108 / SMS": { hi: 'सीधा 108 / SMS उपयोग करें', as: 'প্ৰত্যক্ষ 108 / SMS ব্যৱহাৰ কৰক' },
  "Unable to reach backend logger right now. Dial ambulance services directly:": { hi: 'बैकएंड लॉगर तक अभी नहीं पहुँच पा रहे। सीधे एम्बुलेंस सेवा पर कॉल करें:', as: 'বেকএণ্ড লগাৰলৈ এতিয়া সংযোগ হোৱা নাই। প্ৰত্যক্ষভাৱে এম্বুলেন্স সেৱাত কল কৰক:' },
  "National Emergency Ambulance": { hi: 'राष्ट्रीय आपातकालीन एम्बुलेंस', as: 'ৰাষ্ট্ৰীয় জৰুৰীকালীন এম্বুলেন্স' },
  "Emergency Contact": { hi: 'आपातकालीन संपर्क', as: 'জৰুৰীকালীন যোগাযোগ' },
  "Nearest Emergency Hospital (Demo Preview)": { hi: 'निकटतम आपातकालीन अस्पताल (डेमो पूर्वावलोकन)', as: 'ওচৰৰ জৰুৰীকালীন চিকিৎসালয় (ডেমো পূৰ্বাৱলোকন)' },
  "Emergency SOS / Clinical Triage Trigger": { hi: 'आपातकालीन SOS / नैदानिक ट्राइएज ट्रिगर', as: 'জৰুৰীকালীন SOS / চিকিৎসা ট্ৰিয়াজ ট্ৰিগাৰ' },
  "DEMO SIMULATION — NO REAL CALL OR OFFICIAL ALERT SENT": { hi: 'डेमो सिम्युलेशन — कोई असली कॉल या आधिकारिक अलर्ट नहीं भेजा गया', as: 'ডেমো ছিমুলেশ্যন — কোনো প্ৰকৃত কল বা আনুষ্ঠানিক সতৰ্কতা পঠোৱা নগ’ল' },
  "End Simulation / Close": { hi: 'सिम्युलेशन समाप्त / बंद करें', as: 'ছিমুলেশ্যন শেষ / বন্ধ কৰক' },
  "Pre-fills an instant SMS alert for your registered emergency contact": { hi: 'आपके पंजीकृत आपातकालीन संपर्क के लिए तुरंत SMS अलर्ट तैयार करता है', as: 'আপোনাৰ পঞ্জীকৃত জৰুৰীকালীন যোগাযোগৰ বাবে তৎক্ষণাৎ SMS সতৰ্কতা প্ৰস্তুত কৰে' },
  "Logs your selected hospital reference and emergency location": { hi: 'आपके चुने अस्पताल का संदर्भ और आपातकालीन स्थान दर्ज करता है', as: 'আপুনি বাছনি কৰা চিকিৎসালয়ৰ উল্লেখ আৰু জৰুৰী অৱস্থান লিপিবদ্ধ কৰে' },
  "No hospital location or family SOS phone is saved yet. For immediate emergency help:": { hi: 'अभी कोई अस्पताल स्थान या परिवार SOS फ़ोन सहेजा नहीं है। तुरंत मदद के लिए:', as: 'এতিয়াও কোনো চিকিৎসালয়ৰ অৱস্থান বা পৰিয়াল SOS ফোন সংৰক্ষণ কৰা নাই। তৎক্ষণাৎ সহায়ৰ বাবে:' },
  "Or set your district & family contact in the right sidebar.": { hi: 'या दाएं साइडबार में अपना ज़िला और परिवार संपर्क सेट करें।', as: 'নাইবা সোঁ পাৰ্শ্ববাৰ্টত আপোনাৰ জিলা আৰু পৰিয়ালৰ যোগাযোগ ঠিক কৰক।' },
  "Will prepare SMS for": { hi: 'SMS तैयार होगा', as: 'SMS প্ৰস্তুত হ’ব' },
  "No family phone saved yet — enter one below or dial 108 above.": { hi: 'अभी कोई परिवार फ़ोन सहेजा नहीं है — नीचे लिखें या ऊपर 108 पर कॉल करें।', as: 'এতিয়াও কোনো পৰিয়ালৰ ফোন সংৰক্ষণ কৰা নাই — তলত লিখক নাইবা ওপৰত 108-ত কল কৰক।' },
  "Educational prototype with": { hi: 'शैक्षणिक प्रोटोटाइप, जिसमें', as: 'শিক্ষামূলক প্ৰ’ট’টাইপ, য’ত আছে' },
  "0 tracking cookies": { hi: '0 ट्रैकिंग कुकीज़', as: '0 ট্ৰেকিং কুকী' },
  "Essential browser storage is used only for offline Q&A packs, selected hospital area, and your session state.": { hi: 'आवश्यक ब्राउज़र संग्रह केवल ऑफ़लाइन प्रश्न पैक, चुने क्षेत्र और आपके सत्र के लिए उपयोग होता है।', as: 'প্ৰয়োজনীয় ব্ৰাউজাৰ সংৰক্ষণ কেৱল অফলাইন প্ৰশ্ন পেক, বাছনি কৰা এলেকা আৰু আপোনাৰ ছেশ্যনৰ বাবে ব্যৱহাৰ হয়।' },
  "Accept & Continue": { hi: 'स्वीकार करें और आगे बढ़ें', as: 'গ্ৰহণ কৰি আগবাঢ়ক' },
  "Essential Only": { hi: 'केवल आवश्यक', as: 'কেৱল প্ৰয়োজনীয়' },
  "Privacy and Local Storage Consent Notice": { hi: 'गोपनीयता और लोकल संग्रहण सहमति सूचना', as: 'গোপনীয়তা আৰু স্থানীয় সংৰক্ষণ সন্মতি জাননী' },
  "Started **Symptom Check** (NHS Pathways safety check). Select or type your main symptom and severity/duration:": { hi: '**Symptom Check** शुरू किया (NHS Pathways सुरक्षा जांच)। अपना मुख्य लक्षण और गंभीरता/अवधि चुनें या लिखें:', as: '**Symptom Check** আৰম্ভ হ’ল (NHS Pathways সুৰক্ষা পৰীক্ষা)। আপোনাৰ মূল লক্ষণ আৰু গুৰুত্ব/সময় বাছনি কৰক বা লিখক:' },
  "Active Symptom Check": { hi: 'सक्रिय लक्षण जांच', as: 'সক্ৰিয় লক্ষণ পৰীক্ষা' },
  "🩺 Active Check": { hi: '🩺 सक्रिय जांच', as: '🩺 সক্ৰিয় পৰীক্ষা' },
  "🩺 Symptom Check": { hi: '🩺 लक्षण जांच', as: '🩺 লক্ষণ পৰীক্ষা' },
  "✅ End Consultation": { hi: '✅ परामर्श समाप्त करें', as: '✅ পৰামৰ্শ শেষ কৰক' },
  "⏱️ Simulate 6h Follow-Up": { hi: '⏱️ 6 घंटे बाद का फॉलो-अप देखें', as: '⏱️ 6 ঘণ্টাৰ পিছৰ ফ’লো-আপ চাওক' },
  "Fever · Moderate (101.5°F / 1–3 days)": { hi: 'बुखार · मध्यम (101.5°F / 1–3 दिन)', as: 'জ্বৰ · মধ্যমীয়া (101.5°F / 1–3 দিন)' },
  "Headache · Mild (<24 hours)": { hi: 'सिर दर्द · सामान्य (<24 घंटे)', as: 'মূৰৰ বিষ · সাধাৰণ (<24 ঘণ্টা)' },
  "Dizziness · Moderate (1–3 days)": { hi: 'चक्कर · मध्यम (1–3 दिन)', as: 'মূৰ ঘূৰণি · মধ্যমীয়া (1–3 দিন)' },
  "Post-fever weakness · Mild (<24 hours)": { hi: 'बुखार के बाद कमज़ोरी · सामान्य (<24 घंटे)', as: 'জ্বৰৰ পিছৰ দুৰ্বলতা · সাধাৰণ (<24 ঘণ্টা)' },
  "Confusion or vision changes": { hi: 'भ्रम या दृष्टि में बदलाव', as: 'বিভ্ৰান্তি বা দৃষ্টিৰ পৰিৱৰ্তন' },
  "Stiff neck": { hi: 'गर्दन में अकड़न', as: 'ডিঙি টান' },
  "Fainting / severe weakness": { hi: 'बेहोशी / गंभीर कमज़ोरी', as: 'অজ্ঞান / তীব্ৰ দুৰ্বলতা' },
  "Can't keep fluids down": { hi: 'तरल पदार्थ नहीं रख पा रहे', as: 'তৰল পদাৰ্থ ৰাখিব পৰা নাই' },
  "(what is your temperature if measured)": { hi: '(यदि मापा हो तो आपका तापमान कितना है)', as: '(জোখা হ’লে আপোনাৰ উষ্ণতা কিমান)' },
  "If in doubt, shout": { hi: 'संदेह हो तो ज़ोर से बताएं', as: 'সন্দেহ হ’লে জোৰেৰে কওক' },
  "MODERATE · HOME MONITORING + FAMILY ALERT ELIGIBLE": { hi: 'मध्यम · घर पर निगरानी + परिवार अलर्ट योग्य', as: 'মধ্যমীয়া · ঘৰত নিৰীক্ষণ + পৰিয়াল সতৰ্কতাৰ যোগ্য' },
  "MILD · SELF-CARE ONLY": { hi: 'सामान्य · केवल आत्म-देखभाल', as: 'সাধাৰণ · কেৱল আত্ম-যত্ন' },
  "Clinical Disposition Summary": { hi: 'नैदानिक निष्कर्ष सारांश', as: 'চিকিৎসা সাৰাংশ' },
  "📵 You are offline. Emergency SMS fallback is active.": { hi: '📵 आप ऑफ़लाइन हैं। आपातकालीन SMS विकल्प चालू है।', as: '📵 আপুনি অফলাইন। জৰুৰীকালীন SMS বিকল্প চালু আছে।' },
  "✅ Back online. Emergency system fully operational.": { hi: '✅ फिर से ऑनलाइन। आपातकालीन प्रणाली पूरी तरह चालू है।', as: '✅ পুনৰ অনলাইন। জৰুৰীকালীন ব্যৱস্থা সম্পূৰ্ণৰূপে চালু আছে।' },
  "Voice input is not supported in this browser. Please use Google Chrome or Microsoft Edge.": { hi: 'इस ब्राउज़र में आवाज़ इनपुट समर्थित नहीं है। कृपया Google Chrome या Microsoft Edge का उपयोग करें।', as: 'এই ব্ৰাউজাৰত ভইচ ইনপুট সমৰ্থিত নহয়। অনুগ্ৰহ কৰি Google Chrome বা Microsoft Edge ব্যৱহাৰ কৰক।' },
  "Listening (click to stop)...": { hi: 'सुन रहे हैं (रोकने के लिए क्लिक करें)...', as: 'শুনি আছে (বন্ধ কৰিবলৈ ক্লিক কৰক)...' },
  "⚠️ Weak mobile network detected — switched to Audio-Only Mode to keep voice crystal clear": { hi: '⚠️ कमज़ोर मोबाइल नेटवर्क मिला — आवाज़ स्पष्ट रखने के लिए ऑडियो-ओनली मोड चालू किया', as: '⚠️ দুৰ্বল ম’বাইল নেটৱৰ্ক ধৰা পৰিছে — ভইচ স্পষ্ট ৰাখিবলৈ অডিঅ’-অনলি মোড চালু কৰা হৈছে' },

  /* ── Category-7 follow-up chips (display localized; click sends English) ── */
  "I feel lonely even around people": { hi: 'लोगों के बीच भी अकेला महसूस करता हूँ', as: 'মানুহৰ মাজতো অকলশৰীয়া অনুভৱ কৰোঁ' },
  "How can I meet new people?": { hi: 'मैं नए लोगों से कैसे मिलूँ?', as: 'মই নতুন মানুহক কেনেকৈ লগ পাম?' },
  "Just talk with me for a while": { hi: 'बस थोड़ी देर मुझसे बात करें', as: 'কিছু সময় মোৰ সৈতে কথা পাতক' },
  "I have been sad for weeks": { hi: 'मैं कई सप्ताह से उदास हूँ', as: 'মই কেইবা সপ্তাহ ধৰি দুখী হৈ আছোঁ' },
  "What helps when you feel low?": { hi: 'उदास होने पर क्या मदद करता है?', as: 'মন বেয়া হ’লে কি সহায় কৰে?' },
  "Just listen to me": { hi: 'बस मेरी बात सुनिए', as: 'কেৱল মোৰ কথা শুনক' },
  "I feel empty inside": { hi: 'मुझे अंदर खालीपन लगता है', as: 'মোৰ ভিতৰত খালী লাগে' },
  "Why do I feel numb?": { hi: 'मुझे सुन्न क्यों महसूस होता है?', as: 'মই সুন কিয় অনুভৱ কৰোঁ?' },
  "Just talk with me": { hi: 'बस मुझसे बात करें', as: 'কেৱল মোৰ সৈতে কথা পাতক' },
  "I am tired all the time": { hi: 'मैं हर समय थका रहता हूँ', as: 'মই সদায় ক্লান্ত হৈ থাকোঁ' },
  "How do I rest properly?": { hi: 'मैं ठीक से आराम कैसे करूँ?', as: 'মই কেনেকৈ ভালকৈ জিৰণি ল’ম?' },
  "I need a slow breathing reset": { hi: 'मुझे धीमी सांस से रीसेट चाहिए', as: 'মোক লাহে উশাহৰ ৰিছেট লাগে' },
  "My heart is racing": { hi: 'मेरा दिल तेज़ धड़क रहा है', as: 'মোৰ হৃদস্পন্দন দ্ৰুত হৈছে' },
  "Guide me through breathing": { hi: 'मुझे सांस लेने में मार्गदर्शन करें', as: 'মোক উশাহ লোৱাত সহায় কৰক' },
  "Help me calm down": { hi: 'मुझे शांत होने में मदद करें', as: 'মোক শান্ত হোৱাত সহায় কৰক' },
  "I am bored, let us chat": { hi: 'मैं ऊबा हूँ, चलिए बात करें', as: 'মই আমনি পাইছোঁ, আহক কথা পাতোঁ' },
  "Tell me something interesting": { hi: 'मुझे कुछ दिलचस्प बताएं', as: 'মোক কিবা ৰুচিকৰ কওক' },
  "Suggest a small activity": { hi: 'कोई छोटी गतिविधि सुझाएं', as: 'কোনো সৰু কামৰ পৰামৰ্শ দিয়ক' },
  "I feel overwhelmed": { hi: 'मुझे अभिभूत महसूस होता है', as: 'মই অভিভূত অনুভৱ কৰোঁ' },
  "My thoughts will not stop racing": { hi: 'मेरे विचार रुकने का नाम नहीं लेते', as: 'মোৰ চিন্তা বন্ধ নহয়' },
  "Help me slow down": { hi: 'मुझे धीरे होने में मदद करें', as: 'মোক লাহে হোৱাত সহায় কৰক' },
  "Nobody understands me": { hi: 'कोई मुझे समझता नहीं', as: 'কোনোৱে মোক নুবুজে' },
  "I just need to vent": { hi: 'मुझे बस मन हल्का करना है', as: 'মোক কেৱল মন হালকা কৰিব লাগে' },
  "Help me explain how I feel": { hi: 'मुझे बताने में मदद करें कि मैं कैसा महसूस करता हूँ', as: 'মই কেনেকৈ অনুভৱ কৰোঁ ক’বলৈ মোক সহায় কৰক' },

  /* ── Official Center long fragments (About/Privacy/Terms bodies) ── */
  "educational prototype and brain-health awareness platform": { hi: 'शैक्षणिक प्रोटोटाइप और मस्तिष्क-स्वास्थ्य जागरूकता प्लेटफ़ॉर्म', as: 'শিক্ষামূলক প্ৰ’ট’টাইপ আৰু মগজু-স্বাস্থ্য সজাগতা প্লেটফৰ্ম' },
  "provide medical diagnosis, clinical screening, or guaranteed automated hospital dispatch.": { hi: 'चिकित्सा निदान, नैदानिक जांच या गारंटीकृत स्वचालित अस्पताल डिस्पैच प्रदान नहीं करता।', as: 'চিকিৎসা নিৰ্ণয়, চিকিৎসা পৰীক্ষা বা নিশ্চিত স্বয়ংক্ৰিয় চিকিৎসালয় ডিছপেচ প্ৰদান নকৰে।' },
  "General users seeking medical information": { hi: 'चिकित्सा जानकारी चाहने वाले सामान्य उपयोगकर्ता', as: 'চিকিৎসা তথ্য বিচৰা সাধাৰণ ব্যৱহাৰকাৰী' },
  "AI-powered chatbot for instant health queries": { hi: 'तुरंत स्वास्थ्य प्रश्नों के लिए AI चैटबॉट', as: 'তৎক্ষণাৎ স্বাস্থ্য প্ৰশ্নৰ বাবে AI চেটবট' },
  "Smart suggestion system for accurate questions": { hi: 'सही प्रश्नों के लिए स्मार्ट सुझाव प्रणाली', as: 'সঠিক প্ৰশ্নৰ বাবে স্মাৰ্ট পৰামৰ্শ ব্যৱস্থা' },
  "Chat history with cross-device sync": { hi: 'सभी डिवाइस पर सिंक के साथ चैट इतिहास', as: 'সকলো ডিভাইচত ছিংকৰ সৈতে চেট ইতিহাস' },
  "Brain Health Symptoms Gallery": { hi: 'मस्तिष्क स्वास्थ्य लक्षण गैलरी', as: 'মগজু স্বাস্থ্য লক্ষণ গেলেৰী' },
  "Connect with registered Demo / Test Clinicians via voice/video demo": { hi: 'वॉइस/वीडियो डेमो से पंजीकृत डेमो/टेस्ट क्लीनिशियनों से जुड़ें', as: 'ভইচ/ভিডিঅ’ ডেমোৰে পঞ্জীকৃত ডেমো/টেষ্ট চিকিৎসকৰ সৈতে সংযোগ কৰক' },
  "Emergency SOS to nearest neuro-hospital": { hi: 'निकटतम तंत्रिका-अस्पताल को आपातकालीन SOS', as: 'ওচৰৰ স্নায়ু-চিকিৎসালয়লৈ জৰুৰীকালীন SOS' },
  "Location-based hospital finder": { hi: 'स्थान-आधारित अस्पताल खोज', as: 'অৱস্থান-ভিত্তিক চিকিৎসালয় বিচাৰক' },
  "Clinician demonstration accounts & live WebRTC testing": { hi: 'क्लीनिशियन डेमो अकाउंट और लाइव WebRTC परीक्षण', as: 'চিকিৎসক ডেমো একাউণ্ট আৰু লাইভ WebRTC পৰীক্ষা' },
  "Unverified accounts are explicitly labeled": { hi: 'असत्यापित अकाउंट स्पष्ट रूप से लेबल किए जाते हैं', as: 'অযাচাইকৃত একাউণ্ট স্পষ্টকৈ লেবেল কৰা হয়' },
  "until administrative verification exists.": { hi: 'जब तक प्रशासनिक सत्यापन न हो।', as: 'প্ৰশাসনিক যাচাই নোহোৱালৈকে।' },
  "Professional dashboard with patient management": { hi: 'मरीज़ प्रबंधन के साथ पेशेवर डैशबोर्ड', as: 'ৰোগী ব্যৱস্থাপনাৰ সৈতে পেছাদাৰী ডেশ্বব’ৰ্ড' },
  "Real-time status control (Available/Engaged/Offline)": { hi: 'रीयल-टाइम स्थिति नियंत्रण (उपलब्ध/व्यस्त/ऑफ़लाइन)', as: 'ৰিয়েল-টাইম অৱস্থা নিয়ন্ত্ৰণ (উপলব্ধ/ব্যস্ত/অফলাইন)' },
  "Receive patient consultation requests": { hi: 'मरीज़ परामर्श अनुरोध प्राप्त करें', as: 'ৰোগীৰ পৰামৰ্শ অনুৰোধ লওক' },
  "Voice/Video call interface": { hi: 'वॉइस/वीडियो कॉल इंटरफ़ेस', as: 'ভইচ/ভিডিঅ’ কল ইণ্টাৰফেচ' },
  "Emergency alert notifications": { hi: 'आपातकालीन अलर्ट सूचनाएं', as: 'জৰুৰীকালীন সতৰ্কতা জাননী' },
  "Secure Firebase authentication": { hi: 'सुरक्षित Firebase प्रमाणीकरण', as: 'সুৰক্ষিত Firebase প্ৰমাণীকৰণ' },
  "You can switch modes anytime by logging in through Settings → Login or selecting your role.": { hi: 'आप Settings → Login से या अपना रोल चुनकर कभी भी मोड बदल सकते हैं।', as: 'আপুনি Settings → Login-ৰে নাইবা আপোনাৰ ভূমিকা বাছনি কৰি যিকোনো সময়তে মোড সলনি কৰিব পাৰে।' },
  "Type symptoms in chat or use suggested prompts for instant guidance.": { hi: 'चैट में लक्षण लिखें या तुरंत मार्गदर्शन के लिए सुझाए गए प्रश्न उपयोग करें।', as: 'চেটত লক্ষণ লিখক নাইবা তৎক্ষণাৎ পথনিৰ্দেশৰ বাবে পৰামৰ্শ প্ৰশ্ন ব্যৱহাৰ কৰক।' },
  "Click \"📜 Chat History\" to view or resume previous conversations.": { hi: 'पिछली बातचीत देखने या फिर शुरू करने के लिए \"📜 Chat History\" पर क्लिक करें।', as: 'পূৰ্বৰ কথোপকথন চাবলৈ নাইবা আকৌ আৰম্ভ কৰিবলৈ \"📜 Chat History\"-ত ক্লিক কৰক।' },
  "Click \"🖼️ Symptoms Gallery\" to view visual guides of neurological symptoms.": { hi: 'तंत्रिका लक्षणों की दृश्य गाइड देखने के लिए \"🖼️ Symptoms Gallery\" पर क्लिक करें।', as: 'স্নায়ু লক্ষণৰ দৃশ্য গাইড চাবলৈ \"🖼️ Symptoms Gallery\"-ত ক্লিক কৰক।' },
  "Configure your nearest hospital in the right sidebar for emergency alerts.": { hi: 'आपातकालीन अलर्ट के लिए दाएं साइडबार में अपना निकटतम अस्पताल सेट करें।', as: 'জৰুৰীকালীন সতৰ্কতাৰ বাবে সোঁ পাৰ্শ্ববাৰ্টত আপোনাৰ ওচৰৰ চিকিৎসালয় ঠিক কৰক।' },
  "Click \"👨‍⚕️ Connect to Doctors\" to see available professionals and initiate consultations.": { hi: 'उपलब्ध पेशेवर देखने और परामर्श शुरू करने के लिए \"👨‍⚕️ Connect to Doctors\" पर क्लिक करें।', as: 'উপলব্ধ পেছাদাৰী চাবলৈ আৰু পৰামৰ্শ আৰম্ভ কৰিবলৈ \"👨‍⚕️ Connect to Doctors\"-ত ক্লিক কৰক।' },
  "Press the red \"🚨 Emergency SOS\" button to send instant SOS to your configured hospital.": { hi: 'अपने सेट अस्पताल को तुरंत SOS भेजने के लिए लाल \"🚨 Emergency SOS\" बटन दबाएं।', as: 'আপোনাৰ ঠিক কৰা চিকিৎসালয়লৈ তৎক্ষণাৎ SOS পঠাবলৈ ৰঙা \"🚨 Emergency SOS\" বুটাম টিপক।' },
  "Register with your valid medical license and credentials.": { hi: 'अपने सही चिकित्सा लाइसेंस और क्रेडेंशियल से पंजीकरण करें।', as: 'আপোনাৰ বৈধ চিকিৎসা অনুজ্ঞাপত্ৰ আৰু প্ৰমাণপত্ৰৰে পঞ্জীয়ন কৰক।' },
  "Access your dashboard via Settings → Login.": { hi: 'Settings → Login से अपना डैशबोर्ड खोलें।', as: 'Settings → Login-ৰে আপোনাৰ ডেশ্বব’ৰ্ড খোলক।' },
  "Set your availability (Available/Engaged/Offline) so patients know when you're ready to consult.": { hi: 'अपनी उपलब्धता (उपलब्ध/व्यस्त/ऑफ़लाइन) सेट करें ताकि मरीज़ जानें आप कब परामर्श के लिए तैयार हैं।', as: 'আপোনাৰ উপলব্ধতা (উপলব্ধ/ব্যস্ত/অফলাইন) ঠিক কৰক যাতে ৰোগীয়ে জানে আপুনি কেতিয়া পৰামৰ্শৰ বাবে সাজু আছে।' },
  "Patients can see you in the \"Connect to Doctors\" list and initiate calls.": { hi: 'मरीज़ आपको \"Connect to Doctors\" सूची में देखकर कॉल शुरू कर सकते हैं।', as: 'ৰোগীয়ে আপোনাক \"Connect to Doctors\" তালিকাত দেখি কল আৰম্ভ কৰিব পাৰে।' },
  "NEUROBUDDYY.AI is an informational tool and": { hi: 'NEUROBUDDYY.AI एक जानकारी टूल है और', as: 'NEUROBUDDYY.AI এটা তথ্য সঁজুলি আৰু' },
  "NOT a replacement for professional medical advice, diagnosis, or treatment": { hi: 'पेशेवर चिकित्सा सलाह, निदान या उपचार का विकल्प नहीं है', as: 'পেছাদাৰী চিকিৎসা পৰামৰ্শ, নিৰ্ণয় নাইবা চিকিৎসাৰ বিকল্প নহয়' },
  ". Always consult with qualified healthcare providers for medical concerns. In case of emergency, call your local emergency services (": { hi: '। चिकित्सा चिंताओं के लिए हमेशा योग्य स्वास्थ्य प्रदाताओं से सलाह लें। आपातकाल में अपने स्थानीय आपातकालीन सेवा पर कॉल करें (', as: '। চিকিৎসা সমস্যাৰ বাবে সদায় যোগ্য স্বাস্থ্য সেৱা প্ৰদানকাৰীৰ পৰামৰ্শ লওক। জৰুৰী অৱস্থাত আপোনাৰ স্থানীয় জৰুৰী সেৱাত কল কৰক (' },
  ") immediately.": { hi: ') तुरंत।', as: ') তৎক্ষণাৎ।' },
  "Conversational Neuro-Health Chatbot": { hi: 'संवादात्मक तंत्रिका-स्वास्थ्य चैटबॉट', as: 'কথোপকথন স্নায়ু-স্বাস্থ্য চেটবট' },
  "Emergency Triage & Automated SOS Alerts": { hi: 'आपातकालीन ट्राइएज और स्वचालित SOS अलर्ट', as: 'জৰুৰীকালীন ট্ৰিয়াজ আৰু স্বয়ংক্ৰিয় SOS সতৰ্কতা' },
  "NeuroScore Cognitive Self-Assessment": { hi: 'न्यूरोस्कोर संज्ञानात्मक आत्म-मूल्यांकन', as: 'নিউৰোস্ক’ৰ জ্ঞানীয় আত্ম-মূল্যায়ন' },
  "WebRTC Peer-to-Peer Demo Hub": { hi: 'WebRTC पीयर-टू-पीयर डेमो हब', as: 'WebRTC পিয়াৰ-টু-পিয়াৰ ডেমো হাব' },
  "Account & Profile Data:": { hi: 'अकाउंट और प्रोफ़ाइल डेटा:', as: 'একাউণ্ট আৰু প্ৰফাইল ডেটা:' },
  "Chats, NeuroScores & Support Tickets:": { hi: 'चैट, न्यूरोस्कोर और सहायता टिकट:', as: 'চেট, নিউৰোস্ক’ৰ আৰু সহায় টিকট:' },
  "Selected Hospital Area:": { hi: 'चुना अस्पताल क्षेत्र:', as: 'বাছনি কৰা চিকিৎসালয় এলেকা:' },
  "Signed-in users can download a JSON archive of their Firestore & local records or permanently erase their account and associated data directly inside": { hi: 'साइन-इन उपयोगकर्ता अपने Firestore और स्थानीय रिकॉर्ड का JSON डाउनलोड कर सकते हैं या सीधे अंदर से अपना अकाउंट और डेटा स्थायी रूप से हटा सकते हैं', as: 'ছাইন-ইন ব্যৱহাৰকাৰীয়ে তেওঁলোকৰ Firestore আৰু স্থানীয় ৰেকৰ্ডৰ JSON ডাউনল’ড কৰিব পাৰে নাইবা ভিতৰৰ পৰাই একাউণ্ট আৰু সম্পৰ্কিত ডেটা স্থায়ীভাৱে মচিব পাৰে' },
  "Settings → Profile": { hi: 'सेटिंग्स → प्रोफ़ाइल (Settings → Profile)', as: 'ছেটিংছ → প্ৰফাইল (Settings → Profile)' },
  "is an": { hi: 'एक है', as: 'এটা হ’ল' },
  "(not a certified medical service or legally certified GDPR/DPDP covered entity). Only share non-critical test or awareness details unless consulting a qualified professional independently.": { hi: '(प्रमाणित चिकित्सा सेवा या कानूनी रूप से प्रमाणित GDPR/DPDP कवर इकाई नहीं)। जब तक स्वतंत्र रूप से योग्य पेशेवर से परामर्श न करें, केवल गैर-गंभीर परीक्षण या जागरूकता विवरण साझा करें।', as: '(প্ৰমাণিত চিকিৎসা সেৱা নাইবা আইনীভাৱে প্ৰমাণিত GDPR/DPDP আওতাধীন সত্তা নহয়)। যোগ্য পেছাদাৰীৰ পৰা স্বাধীনভাৱে পৰামৰ্শ নল’লে কেৱল অস-সংকটজনক পৰীক্ষা নাইবা সজাগতা বিৱৰণ শ্বেয়াৰ কৰক।' },
  "NEUROBUDDYY.AI uses strictly necessary client-side storage to preserve application state. We do": { hi: 'NEUROBUDDYY.AI ऐप स्थिति बचाए रखने के लिए केवल आवश्यक क्लाइंट-साइड संग्रहण उपयोग करता है। हम', as: 'NEUROBUDDYY.AI এপ অৱস্থা ৰাখিবলৈ কেৱল প্ৰয়োজনীয় ক্লায়েণ্ট-ছাইড সংৰক্ষণ ব্যৱহাৰ কৰে। আমি' },
  "deploy third-party advertising tracking cookies or monetize user health history.": { hi: 'तृतीय-पक्ष विज्ञापन ट्रैकिंग कुकीज़ तैनात नहीं करते या उपयोगकर्ता स्वास्थ्य इतिहास का मुद्रीकरण नहीं करते।', as: 'তৃতীয়-পক্ষ বিজ্ঞাপন ট্ৰেকিং কুকী ব্যৱহাৰ নকৰোঁ নাইবা ব্যৱহাৰকাৰীৰ স্বাস্থ্য ইতিহাস মুদ্ৰীকৰণ নকৰোঁ।' },
  "Emergency hospital dispatch coordinates": { hi: 'आपातकालीन अस्पताल डिस्पैच निर्देशांक', as: 'জৰুৰীকালীন চিকিৎসালয় ডিছপেচ স্থানাংক' },
  "Dark / Light mode preference": { hi: 'डार्क / लाइट मोड प्राथमिकता', as: 'গাঢ় / পাতল মোড পছন্দ' },
  "Cryptographic session authentication": { hi: 'क्रिप्टोग्राफ़िक सत्र प्रमाणीकरण', as: 'ক্ৰিপ্ট’গ্ৰাফিক ছেশ্যন প্ৰমাণীকৰণ' },
  "Owner-scoped Firestore security rules, Firebase ID token verification on protected API routes, Content-Security-Policy headers, and rate limiting.": { hi: 'मालिक-स्कोप Firestore सुरक्षा नियम, संरक्षित API मार्गों पर Firebase ID टोकन सत्यापन, Content-Security-Policy हेडर, और दर सीमा।', as: 'মালিক-স্ক’প Firestore সুৰক্ষা নিয়ম, সুৰক্ষিত API পথত Firebase ID টোকেন যাচাই, Content-Security-Policy হেডাৰ, আৰু হাৰ সীমা।' },
  "Teleconsultation tools support live testing with accounts labeled": { hi: 'टेलीपरामर्श टूल लेबल अकाउंट के साथ लाइव परीक्षण का समर्थन करते हैं', as: 'টেলি-পৰামৰ্শ সঁজুলিয়ে লেবেল একাউণ্টৰ সৈতে লাইভ পৰীক্ষা সমৰ্থন কৰে' },
  ". Self-registered demo accounts do not represent verified licensed medical practitioners.": { hi: '। स्व-पंजीकृत डेमो अकाउंट सत्यापित लाइसेंसधारी चिकित्सा पेशेवरों का प्रतिनिधित्व नहीं करते।', as: '। স্ব-পঞ্জীকৃত ডেমো একাউণ্ট যাচাইকৃত অনুজ্ঞাপত্ৰধাৰী চিকিৎসা পেছাদাৰীক প্ৰতিনিধিত্ব নকৰে।' },
  "This software is provided as-is for educational and demonstration purposes without medical warranty.": { hi: 'यह सॉफ़्टवेयर शैक्षणिक और प्रदर्शन उद्देश्यों के लिए जैसा है वैसा प्रदान किया गया है, बिना चिकित्सा वारंटी के।', as: 'এই ছফ্টৱেৰ শিক্ষামূলক আৰু প্ৰদৰ্শন উদ্দেশ্যৰ বাবে যেনে আছে তেনেকৈ দিয়া হৈছে, চিকিৎসা ৱাৰেণ্টি নোহোৱাকৈ।' },
  "medical diagnoses, clinical screening, or treatment. Always dial": { hi: 'चिकित्सा निदान, नैदानिक जांच, या उपचार नहीं है। हमेशा डायल करें', as: 'চিকিৎসা নিৰ্ণয়, চিকিৎসা পৰীক্ষা, নাইবা চিকিৎসা নহয়। সদায় ডায়েল কৰক' },
  "directly in any acute medical emergency.": { hi: 'किसी भी तीव्र चिकित्सा आपातकाल में सीधे।', as: 'যিকোনো তীব্ৰ চিকিৎসা জৰুৰীকালীন অৱস্থাত প্ৰত্যক্ষভাৱে।' },
  "Stored under owner-restricted Firebase Firestore documents (": { hi: 'मालिक-प्रतिबंधित Firebase Firestore दस्तावेज़ों में संग्रहीत (', as: 'মালিক-সীমিত Firebase Firestore নথিত সংৰক্ষণ (' },
  ") with consent timestamp metadata.": { hi: ') सहमति टाइमस्टैम्प मेटाडेटा के साथ।', as: ') সন্মতি টাইমষ্টেম্প মেটাডেটাৰ সৈত।' },
  "Stored under owner-only Firestore security rules (": { hi: 'केवल-मालिक Firestore सुरक्षा नियमों के तहत संग्रहीत (', as: 'কেৱল-মালিক Firestore সুৰক্ষা নিয়মৰ অধীনত সংৰক্ষণ (' },
  ") and optional browser": { hi: ') और वैकल्पिक ब्राउज़र', as: ') আৰু ঐচ্ছিক ব্ৰাউজাৰ' },
  "session cache.": { hi: 'सत्र कैश।', as: 'ছেশ্যন কেশ।' },
  "Stored locally in your browser (": { hi: 'आपके ब्राउज़र में स्थानीय रूप से संग्रहीत (', as: 'আপোনাৰ ব্ৰাউজাৰত স্থানীয়ভাৱে সংৰক্ষণ (' },
  ") to look up nearby hospital phone numbers and map links.": { hi: ') आस-पास के अस्पताल फ़ोन नंबर और मैप लिंक खोजने के लिए।', as: ') ওচৰৰ চিকিৎসালয়ৰ ফোন নম্বৰ আৰু মানচিত্ৰ লিংক বিচাৰিবলৈ।' },
  "Instant neurological inquiries supported by Wagner-Fischer fuzzy matching and symptom tokenization. Resolves common concerns like migraines, tremors, vertigo, cluster headaches, and neuropathies in English, Hindi, and Assamese.": { hi: 'Wagner-Fischer फ़ज़ी मैचिंग और लक्षण टोकनाइज़ेशन द्वारा समर्थित तात्कालिक तंत्रिका प्रश्न। माइग्रेन, कंपकंपी, चक्कर, क्लस्टर सिर दर्द और न्यूरोपैथी जैसी आम चिंताओं को English, Hindi और Assamese में हल करता है।', as: 'Wagner-Fischer ফাজি মেচিং আৰু লক্ষণ টোকেনাইজেশ্যনৰ দ্বাৰা সমৰ্থিত তৎক্ষণাৎ স্নায়ু প্ৰশ্ন। মাইগ্ৰেইন, কম্পন, মূৰ ঘূৰণি, ক্লাষ্টাৰ মূৰৰ বিষ আৰু স্নায়ুৰোগৰ দৰে সাধাৰণ সমস্যা English, Hindi আৰু Assamese-ত সমাধান কৰে।' },
  "Rapid recognition of red-flag indicators (stroke/FAST signs, sudden paralysis, severe seizures) with 108/112 quick-dial and emergency hospital dispatch.": { hi: '108/112 त्वरित-डायल और आपातकालीन अस्पताल डिस्पैच के साथ रेड-फ़्लैग संकेतों (स्ट्रोक/FAST संकेत, अचानक पक्षाघात, गंभीर दौरे) की शीघ्र पहचान।', as: '108/112 দ্ৰুত-ডায়েল আৰু জৰুৰীকালীন চিকিৎসালয় ডিছপেচৰ সৈতে ৰেড-ফ্লেগ সংকেত (ষ্ট্ৰ’ক/FAST সংকেত, হঠাৎ পক্ষাঘাত, তীব্ৰ খিঁচুনি)ৰ দ্ৰুত চিনাক্তকৰণ।' },
  "Multi-domain cognitive and motor evaluation checking memory, reaction speed, pattern recognition, and sensory balance with progress tracking.": { hi: 'स्मृति, प्रतिक्रिया गति, पैटर्न पहचान और संवेदी संतुलन की जांच के साथ बहु-डोमेन संज्ञानात्मक और मोटर मूल्यांकन, प्रगति ट्रैकिंग सहित।', as: 'স্মৃতি, প্ৰতিক্ৰিয়া গতি, পেটাৰ্ন চিনাক্তকৰণ আৰু সংবেদনশীল ভাৰসাম্য পৰীক্ষাৰ সৈতে বহু-ডমেইন জ্ঞানীয় আৰু ম’টৰ মূল্যায়ন, অগ্ৰগতি ট্ৰেকিংসহ।' },
  "Real-time video, voice, and Firebase-backed messaging between signed-in patient accounts and Demo / Test Clinicians (or admin-verified clinicians) with camera switching and mute controls.": { hi: 'साइन-इन मरीज़ अकाउंट और डेमो/टेस्ट क्लीनिशियन (या एडमिन-सत्यापित क्लीनिशियन) के बीच रीयल-टाइम वीडियो, आवाज़ और Firebase-समर्थित संदेश, कैमरा स्विचिंग और म्यूट नियंत्रण के साथ।', as: 'ছাইন-ইন ৰোগী একাউণ্ট আৰু ডেমো/টেষ্ট চিকিৎসক (নাইবা এডমিন-যাচাইকৃত চিকিৎসক)ৰ মাজত ৰিয়েল-টাইম ভিডিঅ’, ভইচ আৰু Firebase-সমৰ্থিত বাৰ্তা, কেমেৰা সলনি আৰু মিউট নিয়ন্ত্ৰণৰ সৈতে।' }
};

/* ── Phrase index: normalized English -> {hi, as} ── */
function norm(s) { return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }
function stripTags(s) {
  var d = String(s == null ? '' : s);
  if (typeof document !== 'undefined') {
    var tmp = document.createElement('div'); tmp.innerHTML = d; return tmp.textContent || '';
  }
  return d.replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&');
}
var PHRASE_MAP = {};
Object.keys(TRANSLATIONS).forEach(function (k) {
  var e = norm(stripTags(TRANSLATIONS[k].en));
  if (e) PHRASE_MAP[e] = { hi: stripTags(TRANSLATIONS[k].hi || TRANSLATIONS[k].en), as: stripTags(TRANSLATIONS[k].as || TRANSLATIONS[k].en) };
});
Object.keys(EXTRA_PHRASES).forEach(function (en) {
  var key = norm(en);
  if (key) PHRASE_MAP[key] = { hi: EXTRA_PHRASES[en].hi, as: EXTRA_PHRASES[en].as };
});
var PHRASE_KEYS_SORTED = Object.keys(PHRASE_MAP).sort(function (a, b) { return b.length - a.length; });

function t(key, lang) {
  var dict = TRANSLATIONS[key];
  if (!dict) return key;
  var L = lang || currentLang || 'en';
  return dict[L] || dict.en || key;
}

function translateString(raw, lang) {
  if (!raw || lang === 'en' || lang === 'auto') return raw;
  var lead = (String(raw).match(/^\s*/) || [''])[0];
  var trail = (String(raw).match(/\s*$/) || [''])[0];
  var core = norm(raw);
  if (!core || core.length < 2) return raw;
  var hit = PHRASE_MAP[core];
  if (hit && hit[lang]) return lead + hit[lang] + trail;
  var stripped = core.replace(/^[^\w\u0900-\u097F\u0980-\u09FF]+/u, '');
  if (stripped && stripped !== core) {
    var hit2 = PHRASE_MAP[stripped];
    if (hit2 && hit2[lang]) return lead + core.slice(0, core.indexOf(stripped)) + hit2[lang] + trail;
  }
  /* Symptoms Gallery detail images: alt="<Title> illustration" */
  var ILL = ' illustration';
  if (core.endsWith(ILL)) {
    var pre = norm(core.slice(0, -ILL.length));
    var hitIll = PHRASE_MAP[pre];
    if (hitIll && hitIll[lang]) return lead + hitIll[lang] + (lang === 'hi' ? ' चित्रण' : ' চিত্ৰ') + trail;
  }
  var out = core, changed = false;
  for (var i = 0; i < PHRASE_KEYS_SORTED.length; i++) {
    var en = PHRASE_KEYS_SORTED[i];
    if (en.length < 4 || out.length < en.length) continue;
    var idx = out.indexOf(en);
    if (idx !== -1) {
      var rep = PHRASE_MAP[en][lang];
      if (rep) { out = out.slice(0, idx) + rep + out.slice(idx + en.length); changed = true; }
    }
  }
  return changed ? lead + out + trail : raw;
}

/* ── Category-7 localization (display only; matcher/bot payloads stay English) ── */
var CAT7_KEY_BY_CATEGORY = {
  urgent_severe_hopelessness: 'cat7_crisis_reply',
  personal_lonely: 'cat7_lonely_reply',
  personal_feeling_low: 'cat7_sad_reply',
  personal_emotional_numbness: 'cat7_numb_reply',
  personal_exhausted: 'cat7_exhausted_reply',
  personal_mild_anxiety: 'cat7_anxious_reply',
  personal_bored_chat: 'cat7_bored_reply',
  personal_overwhelmed: 'cat7_overwhelmed_reply',
  personal_unheard: 'cat7_unheard_reply'
};
function localizeCat7Answer(match, lang) {
  var L = lang || currentLang || 'en';
  if (!match || L === 'en' || L === 'auto') return match ? match.answer : '';
  var key = CAT7_KEY_BY_CATEGORY[match.category];
  return key ? t(key, L) : (match.answer || '');
}
function localizeChip(text, lang) {
  var L = lang || currentLang || 'en';
  if (L === 'en' || L === 'auto') return text;
  var hit = PHRASE_MAP[norm(text)];
  return hit && hit[L] ? hit[L] : text;
}

/* ────────────────────────────────────────────────────────────────
   DOM engine (browser only)
   ──────────────────────────────────────────────────────────────── */
var currentLang = 'en';
var _callbacks = [];
var _isTranslating = false;
var _hasNonEnApplied = false;
var observer = null;
var debounceTimer = null;
var _pendingRoots = [];
var SKIP_SELECTOR = 'script, style, textarea, code, pre, .no-translate, [data-no-translate], .user-msg, .bot-msg, .translation-transparency-pill, #topTypingBox, #topTypingContent, #suggestionsList, input, select, option, [data-i18n], [data-i18n-html]';

function normalizeLang(code) {
  var c = String(code || '').trim().toLowerCase();
  if (c === 'hi' || c === 'hi-in' || c === 'hin' || c === 'hindi') return 'hi';
  if (c === 'as' || c === 'as-in' || c === 'asm' || c === 'assamese') return 'as';
  if (c === 'en' || c === 'en-in' || c === 'english') return 'en';
  return 'en';
}
function resolveInitialLang() {
  try {
    var mode = localStorage.getItem('nb_unified_lang');
    if (mode && mode !== 'auto') return normalizeLang(mode);
    var legacy = localStorage.getItem('nb_lang');
    if (legacy) return normalizeLang(legacy);
  } catch (_) {}
  if (typeof window !== 'undefined' && window.NBLanguage && window.NBLanguage.getUiLang) {
    try { return normalizeLang(window.NBLanguage.getUiLang()); } catch (_) {}
  }
  return 'en';
}
function injectStyle() {
  if (!document.head || document.getElementById('nb-i18n-engine-style')) return;
  var st = document.createElement('style');
  st.id = 'nb-i18n-engine-style';
  st.textContent =
    "html[data-lang='hi'] body, html[data-lang='as'] body { font-family: 'Noto Sans', 'Noto Sans Devanagari', 'Noto Sans Bengali', 'Segoe UI', Tahoma, sans-serif; line-height: 1.6; }" +
    "html[data-lang='hi'] button, html[data-lang='as'] button, html[data-lang='hi'] .lang-menu-item, html[data-lang='as'] .lang-menu-item { overflow-wrap: break-word; white-space: normal; }" +
    "html[data-lang='hi'] input, html[data-lang='as'] input, html[data-lang='hi'] textarea, html[data-lang='as'] textarea { overflow-wrap: break-word; }";
  document.head.appendChild(st);
}
function shouldSkipTextNode(node) {
  var parent = node.parentElement;
  if (!parent) return true;
  if (parent.closest && parent.closest(SKIP_SELECTOR)) return true;
  return false;
}
function processTextNode(node, lang) {
  if (node.__nbI18nOrig === undefined) node.__nbI18nOrig = node.nodeValue;
  var orig = node.__nbI18nOrig;
  if (lang === 'en') { if (node.nodeValue !== orig) node.nodeValue = orig; return; }
  var translated = translateString(orig, lang);
  if (translated !== node.nodeValue) node.nodeValue = translated;
}
function processElementAttrs(el, lang) {
  if (!el || el.nodeType !== 1) return;
  var attrs = ['placeholder', 'title', 'aria-label', 'alt'];
  var keyed = {
    'placeholder': el.hasAttribute && el.hasAttribute('data-i18n-placeholder'),
    'title': el.hasAttribute && el.hasAttribute('data-i18n-title'),
    'aria-label': el.hasAttribute && el.hasAttribute('data-i18n-aria')
  };
  attrs.forEach(function (attr) {
    if (keyed[attr]) return;
    var cur = el.getAttribute(attr);
    if (cur == null) return;
    if (!el.__nbI18nOrigAttrs) el.__nbI18nOrigAttrs = {};
    if (el.__nbI18nOrigAttrs[attr] === undefined) el.__nbI18nOrigAttrs[attr] = cur;
    var orig = el.__nbI18nOrigAttrs[attr];
    if (lang === 'en') { if (cur !== orig) el.setAttribute(attr, orig); return; }
    var tr = translateString(orig, lang);
    if (tr !== cur) el.setAttribute(attr, tr);
  });
}
function phraseTranslateSubtree(root, lang) {
  if (!root || typeof document === 'undefined') return;
  if (root.nodeType === 1) {
    processElementAttrs(root, lang);
    root.querySelectorAll('[placeholder], [title], [aria-label], [alt]').forEach(function (el) { processElementAttrs(el, lang); });
  }
  var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: function (node) {
      if (!node.nodeValue || norm(node.nodeValue).length < 2) return NodeFilter.FILTER_REJECT;
      if (shouldSkipTextNode(node)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    }
  });
  var nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  nodes.forEach(function (n) { processTextNode(n, lang); });
}
function applyAttributeKeys(lang) {
  document.querySelectorAll('[data-i18n]').forEach(function (el) {
    var key = el.getAttribute('data-i18n');
    if (!TRANSLATIONS[key]) return;
    var val = t(key, lang);
    if (/<[a-z][^>]*>/i.test(val)) el.innerHTML = val; /* rich keys e.g. welcome_benefits */
    else el.textContent = val;
  });
  document.querySelectorAll('[data-i18n-html]').forEach(function (el) {
    var key = el.getAttribute('data-i18n-html');
    if (TRANSLATIONS[key]) el.innerHTML = t(key, lang);
  });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(function (el) {
    var key = el.getAttribute('data-i18n-placeholder');
    if (TRANSLATIONS[key]) el.placeholder = t(key, lang);
  });
  document.querySelectorAll('[data-i18n-title]').forEach(function (el) {
    var key = el.getAttribute('data-i18n-title');
    if (TRANSLATIONS[key]) el.title = t(key, lang);
  });
  document.querySelectorAll('[data-i18n-aria]').forEach(function (el) {
    var key = el.getAttribute('data-i18n-aria');
    if (TRANSLATIONS[key]) el.setAttribute('aria-label', t(key, lang));
  });
}
function applyLanguage(lang, opts) {
  opts = opts || {};
  var L = normalizeLang(lang);
  currentLang = L;
  if (L !== 'en') _hasNonEnApplied = true;
  _isTranslating = true;
  try {
    document.documentElement.lang = L;
    document.documentElement.setAttribute('data-lang', L);
    if (typeof window !== 'undefined') window.currentLang = L;
    injectStyle();
    applyAttributeKeys(L);
    if (L !== 'en' || _hasNonEnApplied) {
      phraseTranslateSubtree(document.body || document.documentElement, L);
    }
    if (opts.persist !== false) {
      try {
        localStorage.setItem('nb_lang', L);
        if (opts.mode) localStorage.setItem('nb_unified_lang', opts.mode);
        else if (L === 'hi' || L === 'as' || L === 'en') localStorage.setItem('nb_unified_lang', L);
      } catch (_) {}
    }
  } finally {
    if (observer && typeof observer.takeRecords === 'function') observer.takeRecords();
    _isTranslating = false;
  }
  _callbacks.slice().forEach(function (fn) { try { fn(L); } catch (e) { /* callback errors must not break i18n */ } });
  try { window.dispatchEvent(new CustomEvent('nb:i18n-applied', { detail: { lang: L } })); } catch (_) {}
  return L;
}
function isSkippedNode(node) {
  if (!node) return true;
  var el = node.nodeType === 1 ? node : node.parentElement;
  if (!el) return true;
  if (el.closest && el.closest(SKIP_SELECTOR)) return true;
  return false;
}
function scheduleTranslateSubtree(root) {
  if (_isTranslating || (currentLang === 'en' && !_hasNonEnApplied)) return;
  if (root && isSkippedNode(root)) return;
  var targetRoot = (root && root.nodeType === 1) ? root : (root && root.parentElement ? root.parentElement : null);
  if (!targetRoot) return;
  if (_pendingRoots.indexOf(document.body) === -1) {
    if (targetRoot === document.body || _pendingRoots.length >= 20) {
      _pendingRoots = [document.body];
    } else if (_pendingRoots.indexOf(targetRoot) === -1) {
      _pendingRoots.push(targetRoot);
    }
  }
  if (debounceTimer) clearTimeout(debounceTimer);
  debounceTimer = setTimeout(function () {
    debounceTimer = null;
    if (_isTranslating || !document.body) { _pendingRoots = []; return; }
    if (currentLang === 'en' && !_hasNonEnApplied) { _pendingRoots = []; return; }
    var roots = _pendingRoots.slice();
    _pendingRoots = [];
    _isTranslating = true;
    try {
      for (var i = 0; i < roots.length; i++) {
        var r = roots[i];
        if (r && r.isConnected !== false && !isSkippedNode(r)) {
          phraseTranslateSubtree(r, currentLang);
        }
      }
    } finally {
      if (observer && typeof observer.takeRecords === 'function') observer.takeRecords();
      _isTranslating = false;
    }
  }, 150);
}
function startObserver() {
  if (observer || typeof MutationObserver === 'undefined' || !document.body) return;
  observer = new MutationObserver(function (mutations) {
    if (_isTranslating || (currentLang === 'en' && !_hasNonEnApplied)) return;
    for (var i = 0; i < mutations.length; i++) {
      var m = mutations[i];
      if (m.type === 'childList') {
        for (var j = 0; j < m.addedNodes.length; j++) {
          var n = m.addedNodes[j];
          if (n.nodeType === 1) {
            if (!isSkippedNode(n)) scheduleTranslateSubtree(n);
          } else if (n.nodeType === 3 && m.target && !isSkippedNode(m.target)) {
            scheduleTranslateSubtree(m.target);
          }
        }
      } else if (m.type === 'characterData') {
        if (m.target && !isSkippedNode(m.target)) {
          scheduleTranslateSubtree(m.target);
        }
      }
    }
  });
  observer.observe(document.body, { childList: true, subtree: true, characterData: true });
}
function initDomEngine() {
  injectStyle();
  var initial = resolveInitialLang();
  applyLanguage(initial, { persist: false });
  startObserver();
  window.addEventListener('nb:language-change', function (e) {
    var ui = (e.detail && e.detail.uiLang) || (e.detail && e.detail.mode);
    if (ui) applyLanguage(ui, { persist: false });
  });
  window.addEventListener('storage', function (e) {
    if (e.key === 'nb_lang' && e.newValue) applyLanguage(e.newValue, { persist: false });
  });
}
if (typeof document !== 'undefined') {
  /* Pre-paint: set lang/data-lang synchronously (script loads in <head>). */
  try {
    var _early = resolveInitialLang();
    currentLang = _early;
    document.documentElement.lang = _early;
    document.documentElement.setAttribute('data-lang', _early);
  } catch (_) {}
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDomEngine);
  } else {
    initDomEngine();
  }
}

var NBI18n = {
  version: '1.0.0',
  TRANSLATIONS: TRANSLATIONS,
  EXTRA_PHRASES: EXTRA_PHRASES,
  PHRASE_MAP: PHRASE_MAP,
  t: t,
  getLanguage: function () { return currentLang; },
  setLanguage: function (lang, opts) {
    opts = opts || {};
    var raw = String(lang || '').trim().toLowerCase();
    return applyLanguage(lang, { persist: opts.persist !== false, mode: raw === 'auto' ? 'auto' : undefined });
  },
  applyAll: function (lang) { return applyLanguage(lang || currentLang, { persist: false }); },
  onLanguageChange: function (fn) {
    if (typeof fn !== 'function') return function () {};
    _callbacks.push(fn);
    return function () { _callbacks = _callbacks.filter(function (f) { return f !== fn; }); };
  },
  localizeChip: localizeChip,
  localizeCat7Answer: localizeCat7Answer,
  _phraseTranslateSubtree: phraseTranslateSubtree
};
if (typeof window !== 'undefined') window.NBI18n = NBI18n;
if (typeof module !== 'undefined' && module.exports) {
  module.exports = { TRANSLATIONS: TRANSLATIONS, EXTRA_PHRASES: EXTRA_PHRASES, PHRASE_MAP: PHRASE_MAP, NBI18n: NBI18n, t: t, norm: norm, stripTags: stripTags, localizeChip: localizeChip, localizeCat7Answer: localizeCat7Answer };
}
})();

