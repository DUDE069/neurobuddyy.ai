/**
 * NEUROBUDDYY.AI — Structured Mobile-First Symptoms Gallery
 * UMD module: works cleanly in browser & Node unit tests.
 * Provides 28 clinical symptoms across 6 filterable categories with
 * severity badges, expandable clinical guidance, Ask AI, and Guided Check.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(root);
  } else {
    const api = factory(root);
    root.NBSymptomsGallery = api;
    root.toggleGallery = api.toggleGallery;
    root.closeGallery = api.closeGallery;
    root.showImageInfo = api.showImageInfo;
    if (typeof document !== 'undefined') {
      if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => api.init());
      } else {
        api.init();
      }
    }
  }
}(typeof self !== 'undefined' ? self : (typeof window !== 'undefined' ? window : globalThis), function (globalScope) {
  'use strict';

  const CATEGORIES = [
    { id: 'all', icon: '🩺' },
    { id: 'emergency', icon: '🚨' },
    { id: 'neurology', icon: '🧠' },
    { id: 'fever', icon: '🌡️' },
    { id: 'spine', icon: '🦴' },
    { id: 'general', icon: '❤️‍🩹' }
  ];

  const UI_I18N = {
    en: {
      panelTitle: 'Symptoms & Clinical Guide',
      panelSubtitle: 'Tap any symptom for red flags, first steps, or instant triage',
      uploadBtn: 'Upload Medical Report / Rx (Client-Side OCR)',
      searchPlaceholder: 'Filter symptoms...',
      clearSearch: 'Clear search',
      emptyState: 'No symptoms match your filter. Try another keyword or tap "All".',
      countLabel: (n) => `${n} symptom${n === 1 ? '' : 's'}`,
      severity: {
        mild: 'Mild',
        moderate: 'Consult Doctor',
        emergency: 'Emergency'
      },
      categories: {
        all: 'All',
        emergency: 'Emergency',
        neurology: 'Neurology',
        fever: 'Fever',
        spine: 'Spine & Nerves',
        general: 'General'
      },
      sections: {
        feelsLike: 'What it feels like',
        commonCauses: 'Common causes',
        redFlags: 'Red flags (Act fast if...)',
        firstSteps: 'Safe immediate steps'
      },
      askAi: 'Ask AI',
      guidedCheck: 'Guided Check',
      closeLabel: 'Close gallery'
    },
    hi: {
      panelTitle: 'लक्षण और क्लिनिकल गाइड',
      panelSubtitle: 'खतरे के संकेत, प्राथमिक कदम या तुरंत जांच के लिए लक्षण चुनें',
      uploadBtn: 'मेडिकल रिपोर्ट / पर्चा स्कैन करें (सुरक्षित OCR)',
      searchPlaceholder: 'लक्षण खोजें...',
      clearSearch: 'खोज साफ़ करें',
      emptyState: 'कोई लक्षण नहीं मिला। कृपया दूसरा शब्द खोजें या "सभी" चुनें।',
      countLabel: (n) => `${n} लक्षण`,
      severity: {
        mild: 'सामान्य',
        moderate: 'डॉक्टर से मिलें',
        emergency: 'आपातकाल (108)'
      },
      categories: {
        all: 'सभी',
        emergency: 'आपातकाल',
        neurology: 'न्यूरोलॉजी',
        fever: 'बुखार व संक्रमण',
        spine: 'रीढ़ व नसें',
        general: 'सामान्य स्वास्थ्य'
      },
      sections: {
        feelsLike: 'यह कैसा महसूस होता है',
        commonCauses: 'सामान्य कारण',
        redFlags: 'खतरे के संकेत (तुरंत ध्यान दें)',
        firstSteps: 'सुरक्षित प्राथमिक कदम'
      },
      askAi: 'AI से पूछें',
      guidedCheck: 'गाइडेड जांच',
      closeLabel: 'गैलरी बंद करें'
    },
    as: {
      panelTitle: 'লক্ষণ আৰু ক্লিনিকেল গাইড',
      panelSubtitle: 'বিপদ সংকেত, প্ৰাথমিক ব্যৱস্থা বা তৎক্ষণাৎ পৰীক্ষাৰ বাবে লক্ষণ বাছনি কৰক',
      uploadBtn: 'মেডিকেল ৰিপ’ৰ্ট / প্ৰেছক্ৰিপচন স্কেন কৰক (OCR)',
      searchPlaceholder: 'লক্ষণ বিচাৰক...',
      clearSearch: 'সন্ধান মচক',
      emptyState: 'কোনো লক্ষণ পোৱা নগ’ল। অনুগ্ৰহ কৰি বেলেগ শব্দ দিয়ক বা "সকলো" বাছনি কৰক।',
      countLabel: (n) => `${n} টা লক্ষণ`,
      severity: {
        mild: 'সাধাৰণ',
        moderate: 'ডাক্তৰক দেখুৱাওক',
        emergency: 'জৰুৰীকালীন (108)'
      },
      categories: {
        all: 'সকলো',
        emergency: 'জৰুৰীকালীন',
        neurology: 'স্নায়ু ও মগজু',
        fever: 'জ্বৰ ও সংক্ৰমণ',
        spine: 'মেৰুদণ্ড ও স্নায়ু',
        general: 'সাধাৰণ স্বাস্থ্য'
      },
      sections: {
        feelsLike: 'কেনে অনুভৱ হয়',
        commonCauses: 'সাধাৰণ কাৰণসমূহ',
        redFlags: 'বিপদৰ সংকেত (লগে লগে সাৱধান হওক)',
        firstSteps: 'নিৰাপদ প্ৰাথমিক পদক্ষেপ'
      },
      askAi: 'AI-ক সোধক',
      guidedCheck: 'গাইডেড পৰীক্ষা',
      closeLabel: 'গেলাৰী বন্ধ কৰক'
    }
  };

  const SYMPTOMS_CATALOG = [
    // ── 1. Emergency Red Flags (108) (6 items) ────────────────────────────
    {
      id: 'fast-stroke-signs',
      title: 'FAST Stroke Signs',
      category: 'emergency',
      severity: 'emergency',
      icon: '🚨',
      summary: 'Sudden face drooping, arm weakness, or slurred speech.',
      feelsLike: 'One side of the face feels numb or droops when smiling, one arm drifts down, or speech sounds slurred and garbled.',
      commonCauses: ['Ischemic stroke (blocked brain artery)', 'Hemorrhagic stroke (brain bleed)', 'Transient Ischemic Attack (TIA)'],
      redFlags: ['Sudden face/arm/leg weakness on one side', 'Slurred or confused speech', 'Sudden vision loss or severe balance loss'],
      firstSteps: ['Call 108 / 112 immediately — every minute saves brain cells', 'Note exact symptom onset time', 'Do NOT give food, water, or aspirin without medical advice'],
      chatPrompt: 'Someone has sudden face drooping, one-sided arm weakness, or slurred speech. What emergency stroke steps should we take right now?',
      triageTrigger: 'Sudden face drooping and one-sided arm weakness with slurred speech'
    },
    {
      id: 'thunderclap-headache',
      title: 'Thunderclap Worst Headache',
      category: 'emergency',
      severity: 'emergency',
      icon: '⚡',
      summary: 'Sudden explosive "worst headache of my life" peaking in seconds.',
      feelsLike: 'An abrupt, blinding explosion of pain in the head reaching peak intensity within 60 seconds.',
      commonCauses: ['Subarachnoid hemorrhage (aneurysm bleed)', 'Cerebral venous thrombosis', 'Hypertensive crisis or arterial dissection'],
      redFlags: ['Peaks within seconds to minutes', 'Accompanied by vomiting, stiff neck, or blurred vision', 'Fainting, confusion, or seizure'],
      firstSteps: ['Call 108 / 112 or go to an emergency room immediately', 'Keep the person calm, lying still with head slightly raised', 'Do NOT take painkillers and try to sleep it off'],
      chatPrompt: 'I am having a sudden explosive thunderclap headache that peaked within seconds. Is this an emergency?',
      triageTrigger: 'Sudden worst headache of my life peaking within seconds'
    },
    {
      id: 'stiff-neck-fever',
      title: 'Stiff Neck + High Fever',
      category: 'emergency',
      severity: 'emergency',
      icon: '🤒',
      summary: 'High fever with painful inability to bend chin toward chest.',
      feelsLike: 'Intense neck rigidity and pain when flexing forward, paired with high fever, light sensitivity, or drowsiness.',
      commonCauses: ['Bacterial or viral meningitis', 'Encephalitis', 'Severe deep neck space infection'],
      redFlags: ['Inability to touch chin to chest', 'Purple/non-fading skin rash', 'Confusion, extreme drowsiness, or seizures'],
      firstSteps: ['Seek emergency hospital care immediately (call 108 / 112)', 'Dim bright lights if eyes hurt', 'Do not delay evaluation waiting for home remedies'],
      chatPrompt: 'I have a high fever with a stiff neck and sensitivity to light. What should I do urgently?',
      triageTrigger: 'High fever with stiff neck and severe headache'
    },
    {
      id: 'chest-pain-pressure',
      title: 'Chest Pain / Pressure',
      category: 'emergency',
      severity: 'emergency',
      icon: '💔',
      summary: 'Squeezing, heavy, or burning chest discomfort spreading to arm or jaw.',
      feelsLike: 'Heavy pressure, tightness, or crushing pain in the center or left chest, often with cold sweat or nausea.',
      commonCauses: ['Acute coronary syndrome / Heart attack', 'Pulmonary embolism', 'Severe acid reflux or panic attack (must rule out cardiac first)'],
      redFlags: ['Pain radiating to left arm, shoulder, neck, or jaw', 'Cold sweating, breathlessness, or dizziness', 'Pain lasting more than 5 minutes at rest'],
      firstSteps: ['Stop all exertion, sit upright calmly, and call 108 / 112', 'Loosen tight collar or clothing', 'Never drive yourself to the hospital'],
      chatPrompt: 'I am experiencing chest pain and pressure with sweating. What emergency actions should I take?',
      triageTrigger: 'Chest pain and tightness with shortness of breath'
    },
    {
      id: 'severe-breathing-difficulty',
      title: 'Severe Breathing Difficulty',
      category: 'emergency',
      severity: 'emergency',
      icon: '🫁',
      summary: 'Gasping for air, inability to speak full sentences, or bluish lips.',
      feelsLike: 'Chest tightness and air hunger where each breath feels shallow or blocked, often accompanied by wheezing.',
      commonCauses: ['Severe asthma attack or COPD flare', 'Pneumonia or fluid in lungs', 'Severe allergic reaction (anaphylaxis)'],
      redFlags: ['Bluish lips or fingertips (SpO2 < 92%)', 'Unable to speak full sentences', 'Chest pain, stridor, or rapid exhaustion'],
      firstSteps: ['Sit upright leaning slightly forward — do not lie flat', 'Call 108 / 112 immediately', 'Use prescribed rescue inhaler if already prescribed for asthma'],
      chatPrompt: 'I am having severe difficulty breathing and feel breathless even at rest. What should I do immediately?',
      triageTrigger: 'Severe shortness of breath and difficulty breathing'
    },
    {
      id: 'fainting-blackout',
      title: 'Fainting / Blackout',
      category: 'emergency',
      severity: 'emergency',
      icon: '😵',
      summary: 'Brief or prolonged loss of consciousness or sudden collapse.',
      feelsLike: 'Sudden tunnel vision, ringing ears, cold sweat, followed by collapsing and losing awareness.',
      commonCauses: ['Heart rhythm disturbance (arrhythmia)', 'Vasovagal syncope or severe dehydration', 'Low blood sugar, stroke, or seizure'],
      redFlags: ['Does not wake up within 1 minute', 'Occurred during exercise or with chest pain/palpitations', 'Head injury from the fall or tongue biting'],
      firstSteps: ['Lay the person flat on their back and check breathing', 'If unresponsive or breathing normally after collapse, turn gently onto one side', 'Call 108 / 112 if slow to wake, injured, or elderly'],
      chatPrompt: 'Someone fainted and lost consciousness briefly. How do I check if it is dangerous?',
      triageTrigger: 'Sudden fainting and loss of consciousness'
    },

    // ── 2. Neurology & Brain (8 items) ────────────────────────────────────
    {
      id: 'migraine-headache',
      title: 'Migraine / One-Sided Headache',
      category: 'neurology',
      severity: 'moderate',
      icon: '🤕',
      summary: 'Throbbing one-sided head pain with nausea or light/sound sensitivity.',
      feelsLike: 'Pulsating moderate-to-severe pain on one temple or behind one eye, sometimes preceded by zig-zag visual aura.',
      commonCauses: ['Neurovascular migraine trigger', 'Missed meals, dehydration, or irregular sleep', 'Bright glare, strong odors, or hormonal shifts'],
      redFlags: ['First-ever severe headache after age 50', 'Accompanied by fever, weakness, or slurred speech', 'Headache steadily worsening over days'],
      firstSteps: ['Rest in a quiet, dark room and sip water', 'Apply a cool compress to forehead or temples', 'Consult a doctor if migraines occur > 4 days/month'],
      chatPrompt: 'I have a throbbing one-sided migraine headache with nausea and sensitivity to light. How can I manage and prevent it?',
      triageTrigger: 'Throbbing one-sided migraine headache with nausea'
    },
    {
      id: 'tension-headache',
      title: 'Tension Headache',
      category: 'neurology',
      severity: 'mild',
      icon: '😣',
      summary: 'Dull tight band-like ache across forehead, temples, or back of neck.',
      feelsLike: 'Steady dull pressure squeezing both sides of the head like a tight headband, without throbbing.',
      commonCauses: ['Mental stress or prolonged screen posture', 'Neck and shoulder muscle tightness', 'Dehydration or eye strain'],
      redFlags: ['Sudden thunderclap onset', 'Fever, confusion, or vision changes', 'Pain after a head blow'],
      firstSteps: ['Take a 15-minute screen break and hydrate', 'Gently stretch neck and shoulders or use warm neck compress', 'Practice slow breathing and ensure 7–8 hours sleep'],
      chatPrompt: 'I have a tight band-like tension headache around my forehead and neck after screen work. What safe relief steps help?',
      triageTrigger: 'Mild dull tension headache across both sides of forehead'
    },
    {
      id: 'vertigo-spinning',
      title: 'Vertigo / Room Spinning',
      category: 'neurology',
      severity: 'moderate',
      icon: '🌀',
      summary: 'False sensation that the room is spinning when turning head or lying down.',
      feelsLike: 'Sudden spinning dizziness lasting seconds to hours, worsened by rolling over in bed or looking up.',
      commonCauses: ['BPPV (inner ear crystal displacement)', 'Vestibular neuritis / ear infection', 'Brainstem or cerebellar stroke (rare but critical)'],
      redFlags: ['Double vision, slurred speech, or swallowing trouble', 'Weakness/numbness in face or limbs', 'Inability to walk without falling'],
      firstSteps: ['Sit or lie still with eyes fixed on a stationary point', 'Move head slowly and avoid sudden bending', 'See a doctor for Epley maneuver or central vertigo screening'],
      chatPrompt: 'The room feels like it is spinning when I turn my head (vertigo). What causes this and when should I worry?',
      triageTrigger: 'Vertigo and room spinning sensation with imbalance'
    },
    {
      id: 'sudden-numbness-tingling',
      title: 'Sudden Numbness or Tingling',
      category: 'neurology',
      severity: 'moderate',
      icon: '🖐️',
      summary: 'Pins-and-needles or loss of feeling in face, arm, hand, or leg.',
      feelsLike: 'Prickling "pins and needles", dead weight, or reduced touch sensation in a limb or side of the body.',
      commonCauses: ['Peripheral nerve compression (carpal tunnel / disc)', 'Diabetic neuropathy or Vitamin B12 deficiency', 'TIA / Stroke (if sudden and one-sided)'],
      redFlags: ['Sudden onset affecting one side of face, arm, or leg', 'Combined with weakness or speech difficulty', 'Numbness in groin/saddle area with bladder trouble'],
      firstSteps: ['Check FAST signs immediately if onset is sudden', 'Change posture if a limb merely fell asleep', 'Book a neurological check for persistent or recurring tingling'],
      chatPrompt: 'I am feeling numbness and tingling pins-and-needles. How do I tell nerve compression from a stroke or B12 deficiency?',
      triageTrigger: 'Numbness and tingling sensation in hands or legs'
    },
    {
      id: 'hand-tremor-shaking',
      title: 'Hand Tremor / Shaking',
      category: 'neurology',
      severity: 'moderate',
      icon: '🤲',
      summary: 'Involuntary rhythmic shaking of fingers, hands, or head.',
      feelsLike: 'Unsteady trembling when holding a cup or resting hands in your lap, often worse during stress or fatigue.',
      commonCauses: ['Essential tremor', 'Excess caffeine, anxiety, or thyroid overactivity', 'Parkinsonism or medication side effects'],
      redFlags: ['Sudden onset with weakness or slurred speech', 'Slowness, stiffness, and shuffling walk', 'Sweating, racing heart, and shakiness (low sugar)'],
      firstSteps: ['Check blood sugar if accompanied by sweating/hunger', 'Cut back on excess caffeine and track when shaking appears (rest vs action)', 'Record a short video to show a neurologist'],
      chatPrompt: 'My hands have been shaking/trembling noticeably. What are the common neurological and metabolic causes?',
      triageTrigger: 'Involuntary hand tremor and shaking'
    },
    {
      id: 'seizure-fits-warning',
      title: 'Seizure / Fits Warning',
      category: 'neurology',
      severity: 'emergency',
      icon: '🧠',
      summary: 'Uncontrolled jerking, blank staring spells, or post-episode confusion.',
      feelsLike: 'Sudden aura (strange smell/rising stomach feeling), followed by blank staring or rhythmic limb jerking and drowsiness.',
      commonCauses: ['Epilepsy or missed anti-seizure dose', 'High fever (febrile seizure in children) or brain infection', 'Low blood sugar, severe electrolyte drop, or head injury'],
      redFlags: ['Seizure lasting > 5 minutes', 'Repeated fits without waking up in between', 'First-ever seizure, pregnancy, or breathing difficulty'],
      firstSteps: ['Turn the person gently onto their side and cushion their head', 'NEVER force anything into their mouth or restrain limbs', 'Time the episode and call 108 / 112 if > 5 minutes or first seizure'],
      chatPrompt: 'What should be done during and after a seizure or epileptic fit, and when is emergency care needed?',
      triageTrigger: 'Seizure or fits episode with involuntary jerking'
    },
    {
      id: 'sudden-confusion-memory-fog',
      title: 'Sudden Confusion / Memory Fog',
      category: 'neurology',
      severity: 'moderate',
      icon: '🌫️',
      summary: 'Disorientation to time/place, trouble finding words, or new forgetfulness.',
      feelsLike: 'Mental fog, repeating questions, forgetting recent conversations, or feeling suddenly confused.',
      commonCauses: ['Vitamin B12 deficiency or thyroid imbalance', 'Infection (UTI/fever in elderly) or dehydration', 'Medication side effects, stroke, or cognitive decline'],
      redFlags: ['Appeared abruptly over minutes or hours', 'Paired with fever, slurred speech, or one-sided weakness', 'Getting lost in familiar places'],
      firstSteps: ['If sudden, treat as urgent medical evaluation (rule out stroke/low sugar)', 'Check hydration, medications, and recent fever', 'Schedule blood tests (B12, TSH, electrolytes) with a doctor'],
      chatPrompt: 'Someone is experiencing sudden confusion and memory fog. What urgent and reversible causes should be checked?',
      triageTrigger: 'Sudden confusion and memory loss'
    },
    {
      id: 'bells-palsy-facial-weakness',
      title: "Bell's Palsy / Facial Weakness",
      category: 'neurology',
      severity: 'moderate',
      icon: '😶',
      summary: 'Sudden weakness on one side of the face affecting eyebrow, eye closure, or smile.',
      feelsLike: 'One side of the face feels stiff or droopy, eye waters or struggles to blink shut, and taste may feel altered.',
      commonCauses: ['Bell’s palsy (facial nerve inflammation)', 'Acute stroke (must always be ruled out urgently!)', 'Ear infection or shingles near the ear'],
      redFlags: ['Forehead can still wrinkle normally (higher stroke suspicion!)', 'Arm/leg weakness or slurred speech alongside facial droop', 'Severe ear pain or blisters'],
      firstSteps: ['Seek urgent medical assessment the same day to rule out stroke', 'Protect the open eye with lubricating eye drops and an eye shield at night', 'Early doctor-prescribed steroids improve Bell’s palsy recovery if started within 72h'],
      chatPrompt: 'One side of the face is drooping or weak. How do doctors tell Bell’s palsy apart from a stroke?',
      triageTrigger: 'Sudden one-sided facial weakness or drooping'
    },

    // ── 3. Fever & Infections (4 items) ───────────────────────────────────
    {
      id: 'viral-fever',
      title: 'Viral Fever',
      category: 'fever',
      severity: 'mild',
      icon: '🌡️',
      summary: 'Elevated temperature (> 100.4°F / 38°C) with body ache and fatigue.',
      feelsLike: 'Warm flushed skin, generalized body ache, mild headache, and low appetite.',
      commonCauses: ['Seasonal viral respiratory infection', 'Flu / Influenza', 'Mild gastrointestinal viral bug'],
      redFlags: ['Temperature >= 103°F (39.4°C) or fever > 3 days', 'Stiff neck, confusion, rash, or breathing trouble', 'Fever in infants < 3 months'],
      firstSteps: ['Stay well hydrated with water, ORS, or clear soup', 'Wear light cotton clothes and rest in a cool room', 'Monitor temperature every 4–6 hours; consult a doctor before taking medicines'],
      chatPrompt: 'I have a viral fever with body aches. How should I monitor it safely and when should I see a doctor?',
      triageTrigger: 'Fever and body ache'
    },
    {
      id: 'dengue-warning-signs',
      title: 'Dengue Warning Signs',
      category: 'fever',
      severity: 'moderate',
      icon: '🦟',
      summary: 'High fever with severe pain behind eyes, joint pain, or platelet drop.',
      feelsLike: 'Sudden high fever, intense headache behind the eyes, severe bone/joint ache, and skin rash or nausea.',
      commonCauses: ['Dengue virus transmitted by Aedes mosquitoes', 'Secondary viral hemorrhagic phase around day 3–6'],
      redFlags: ['Severe belly pain or persistent vomiting', 'Bleeding gums/nose, blood in stool/vomit, or red skin spots', 'Extreme weakness, cold hands, or rapid drop in platelets'],
      firstSteps: ['Do NOT take ibuprofen, aspirin, or diclofenac (bleeding risk!)', 'Drink ORS and fluids consistently; track urine output', 'Get CBC + Dengue NS1/IgM test as advised by a physician'],
      chatPrompt: 'I have high fever and pain behind my eyes — could this be dengue, and what warning signs require hospital admission?',
      triageTrigger: 'High fever with severe headache behind eyes and body pain'
    },
    {
      id: 'chills-shivering-malaria',
      title: 'Chills & Shivering (Malaria/Infection)',
      category: 'fever',
      severity: 'moderate',
      icon: '🥶',
      summary: 'Sudden rigors, teeth-chattering chills followed by fever spikes and sweating.',
      feelsLike: 'Intense uncontrollable shivering despite blankets, followed by high fever and drenching sweats.',
      commonCauses: ['Malaria or typhoid infection', 'Urinary tract infection (UTI) or kidney infection', 'Bacterial bloodstream infection'],
      redFlags: ['Yellow eyes (jaundice) or dark tea-colored urine', 'Confusion, extreme drowsiness, or low BP', 'Shaking chills with severe back/flank pain'],
      firstSteps: ['Use a light blanket during chills — remove heavy layers once fever spikes', 'Hydrate with ORS and water', 'Get blood smear / malaria antigen / urine evaluation promptly'],
      chatPrompt: 'I am having severe chills and shivering followed by high fever. What infections cause this and what tests should I ask for?',
      triageTrigger: 'High fever with severe chills and shivering'
    },
    {
      id: 'persistent-cough-cold',
      title: 'Persistent Cough & Cold',
      category: 'fever',
      severity: 'mild',
      icon: '😷',
      summary: 'Dry or mucus cough with sore throat, blocked nose, or mild wheeze.',
      feelsLike: 'Tickling throat irritation or chest congestion triggering coughing fits, especially at night.',
      commonCauses: ['Upper respiratory viral infection', 'Post-nasal drip, allergies, or asthma', 'Acid reflux or prolonged post-viral airway sensitivity'],
      redFlags: ['Coughing up blood or rust-colored phlegm', 'High fever, chest pain, or shortness of breath', 'Cough lasting longer than 3 weeks or unexplained weight loss'],
      firstSteps: ['Sip warm water/honey-ginger (for >1 yr old) and inhale clean steam', 'Avoid smoke, dust, and cold drafts', 'Consult a doctor if cough lasts > 2–3 weeks or breathing feels tight'],
      chatPrompt: 'I have a persistent cough and congestion. How can I soothe it safely and when do I need a chest evaluation?',
      triageTrigger: 'Persistent cough and throat congestion'
    },

    // ── 4. Spine & Nerves (4 items) ───────────────────────────────────────
    {
      id: 'sciatica-leg-nerve-pain',
      title: 'Sciatica / Leg Nerve Pain',
      category: 'spine',
      severity: 'moderate',
      icon: '⚡',
      summary: 'Sharp shooting pain radiating from lower back down one buttock and leg.',
      feelsLike: 'Electric shock, burning, or shooting ache running down the back of one thigh into the calf or foot.',
      commonCauses: ['Lumbar slipped/herniated disc pressing the sciatic nerve', 'Piriformis muscle tightness', 'Spinal canal narrowing (stenosis)'],
      redFlags: ['New difficulty lifting the front of your foot (foot drop)', 'Numbness in groin/inner thighs ("saddle anesthesia")', 'Loss of bladder or bowel control (Cauda Equina emergency!)'],
      firstSteps: ['Avoid heavy lifting and prolonged slouching', 'Take gentle short walks rather than strict bed rest', 'Seek emergency care immediately if bladder/bowel or groin numbness occurs'],
      chatPrompt: 'I have sharp shooting pain going from my lower back down one leg (sciatica). What movements help and what red flags mean emergency?',
      triageTrigger: 'Lower back pain radiating down one leg with tingling'
    },
    {
      id: 'lower-back-slipped-disc',
      title: 'Lower Back / Slipped Disc Pain',
      category: 'spine',
      severity: 'mild',
      icon: '🦴',
      summary: 'Localized lumbar stiffness, spasm, or ache aggravated by bending.',
      feelsLike: 'Deep ache or sudden muscle lock in the lower back when standing up, bending, or coughing.',
      commonCauses: ['Lumbar muscle/ligament strain', 'Disc bulge from improper lifting or weak core', 'Prolonged sitting posture'],
      redFlags: ['Leg weakness, foot drop, or numbness', 'Pain following a fall or traffic accident', 'Fever, unexplained weight loss, or bladder changes'],
      firstSteps: ['Use gentle heat or ice packs for 15–20 minutes', 'Keep gently active with short flat walks', 'Sleep on your side with a pillow between your knees'],
      chatPrompt: 'I have lower back pain and stiffness. How do I recover safely and tell simple strain from a slipped disc?',
      triageTrigger: 'Lower back pain and stiffness'
    },
    {
      id: 'neck-pain-radiating-arm',
      title: 'Neck Pain Radiating to Arm',
      category: 'spine',
      severity: 'moderate',
      icon: '💆',
      summary: 'Cervical neck stiffness sending tingling, ache, or weakness into shoulder/fingers.',
      feelsLike: 'Stiff sore neck paired with aching or tingling along the shoulder blade, upper arm, or fingertips.',
      commonCauses: ['Cervical disc bulge (radiculopathy)', 'Tech-neck posture strain', 'Cervical spondylosis'],
      redFlags: ['Weak grip, dropping objects, or unsteady walking', 'Stiff neck WITH high fever (meningitis risk)', 'Left-arm ache with chest tightness/sweating (heart risk)'],
      firstSteps: ['Raise screens to eye level and avoid cradling phone with shoulder', 'Apply gentle warmth to tight neck muscles', 'See a doctor/physiotherapist if arm tingling or weakness persists'],
      chatPrompt: 'My neck pain is radiating down into my arm and fingers. Could this be a pinched cervical nerve?',
      triageTrigger: 'Neck pain radiating into arm with tingling'
    },
    {
      id: 'burning-feet-neuropathy',
      title: 'Burning Feet (Neuropathy)',
      category: 'spine',
      severity: 'moderate',
      icon: '🔥',
      summary: 'Hot, burning, or prickling discomfort in both soles, worse at night.',
      feelsLike: 'Soles of the feet feel unusually hot, tingling, or hypersensitive to bedsheets at night.',
      commonCauses: ['Diabetic peripheral neuropathy', 'Vitamin B12 or B6 deficiency', 'Hypothyroidism or kidney issues'],
      redFlags: ['Foot ulcers, unnoticed cuts, or color changes', 'Rapidly ascending weakness in both legs', 'Loss of balance when eyes are closed'],
      firstSteps: ['Check fasting blood sugar, HbA1c, and Vitamin B12 levels', 'Inspect feet daily for blisters/cuts and wear cushioned footwear', 'Avoid soaking numb feet in very hot water (burn risk)'],
      chatPrompt: 'Both my feet burn and tingle, especially at night. What tests check for diabetic neuropathy or B12 deficiency?',
      triageTrigger: 'Burning and tingling pain in both feet'
    },

    // ── 5. Everyday & General (6 items) ───────────────────────────────────
    {
      id: 'blood-pressure-symptoms',
      title: 'High/Low Blood Pressure Symptoms',
      category: 'general',
      severity: 'moderate',
      icon: '🩺',
      summary: 'Headache/flushing from BP spikes or lightheadedness from low BP.',
      feelsLike: 'Back-of-head throbbing, nosebleed, or chest unease with high BP; wooziness and blurry vision with low BP.',
      commonCauses: ['Skipped BP medication or high salt/stress', 'Dehydration or excess BP dose causing low BP', 'Hypertensive urgency (>= 180/120 mmHg)'],
      redFlags: ['BP >= 180/120 mmHg with chest pain, breathlessness, or vision/speech change', 'Fainting or cold clammy skin', 'Severe headache in pregnancy (preeclampsia risk)'],
      firstSteps: ['Sit quietly for 5 minutes and take two accurate BP readings', 'Do not double-dose missed BP pills without advice', 'Seek emergency care if BP >= 180/120 with symptoms'],
      chatPrompt: 'My blood pressure reading feels abnormal and I feel dizzy/headache. How do I interpret BP numbers and know when it is urgent?',
      triageTrigger: 'Dizziness and headache with abnormal blood pressure'
    },
    {
      id: 'low-blood-sugar',
      title: 'Low Blood Sugar (Sweating/Shaking)',
      category: 'general',
      severity: 'moderate',
      icon: '🍬',
      summary: 'Sudden cold sweat, trembling, fast pulse, hunger, or confusion (< 70 mg/dL).',
      feelsLike: 'Sudden shakiness, clammy sweat, racing heartbeat, irritability, or brain fog.',
      commonCauses: ['Delayed meal after diabetes insulin/sulfonylurea', 'Intense unaccustomed exercise', 'Alcohol on an empty stomach'],
      redFlags: ['Confusion, slurred speech, or drowsiness', 'Seizure or unconsciousness (NEVER put food/drink in mouth if unconscious!)', 'Repeated drops below 54 mg/dL'],
      firstSteps: ['If awake & able to swallow: take 15g fast carbs (3 tsp glucose/sugar in water or 1/2 glass juice)', 'Re-check blood sugar after 15 minutes (15-15 rule)', 'If drowsy/unconscious, call 108 immediately'],
      chatPrompt: 'I am sweating, shaking, and suspect low blood sugar. What is the safe 15-15 emergency rule?',
      triageTrigger: 'Sudden sweating, shaking, and weakness from low blood sugar'
    },
    {
      id: 'dizziness-on-standing',
      title: 'Dizziness on Standing',
      category: 'general',
      severity: 'mild',
      icon: '💫',
      summary: 'Brief lightheadedness or darkened vision right after standing up.',
      feelsLike: 'A 5–30 second wave of wooziness or greying vision when rising quickly from bed or a chair.',
      commonCauses: ['Orthostatic hypotension (temporary BP drop)', 'Dehydration or anemia (low hemoglobin)', 'Blood pressure or prostate medications'],
      redFlags: ['Leads to fainting or falls', 'Accompanied by chest pain or black tarry stools', 'Persists continuously while seated'],
      firstSteps: ['Sit on the edge of the bed for 30 seconds before standing', 'Drink adequate water/ORS throughout the day', 'Check hemoglobin and standing vs sitting BP if frequent'],
      chatPrompt: 'I feel dizzy for a few seconds whenever I stand up quickly. How can I prevent it and what tests should I consider?',
      triageTrigger: 'Dizziness and lightheadedness on standing up'
    },
    {
      id: 'insomnia-chronic-fatigue',
      title: 'Insomnia & Chronic Fatigue',
      category: 'general',
      severity: 'mild',
      icon: '😴',
      summary: 'Difficulty falling/staying asleep and daytime exhaustion or low focus.',
      feelsLike: 'Lying awake with a racing mind, waking unrefreshed, and feeling heavy daytime tiredness.',
      commonCauses: ['Irregular sleep timing and late-night screens', 'Sleep apnea (loud snoring + daytime sleepiness)', 'Anemia, thyroid disorder, Vitamin D/B12 deficiency, or stress'],
      redFlags: ['Witnessed breathing pauses during sleep', 'Severe unintended weight change or persistent sadness', 'Falling asleep unintentionally while driving'],
      firstSteps: ['Fix a consistent wake-up time and keep screens off 45 mins before bed', 'Avoid caffeine after 2 PM', 'Ask a doctor to screen Hemoglobin, TSH, B12, and Vitamin D if fatigue > 3 weeks'],
      chatPrompt: 'I have trouble sleeping and feel exhausted all day. What medical causes like thyroid, B12, or sleep apnea should be ruled out?',
      triageTrigger: 'Insomnia and persistent daytime fatigue'
    },
    {
      id: 'acidity-stomach-pain',
      title: 'Acidity / Severe Stomach Pain',
      category: 'general',
      severity: 'mild',
      icon: '🤢',
      summary: 'Burning upper belly/heartburn, bloating, or cramping abdominal pain.',
      feelsLike: 'Sour burning rising behind the breastbone after meals, or sharp/cramping belly tenderness.',
      commonCauses: ['Acid reflux (GERD) or gastritis', 'Spicy/late meals or painkiller (NSAID) irritation', 'Gallstones, ulcer, or appendicitis (if sharp right-lower pain)'],
      redFlags: ['Pain in upper chest/jaw with sweating (rule out heart attack!)', 'Sharp right-lower belly pain with fever', 'Vomiting blood or black/bloody stools'],
      firstSteps: ['Stay upright for 2–3 hours after eating', 'Eat smaller, blander meals and avoid excess tea/coffee/fried food', 'Seek urgent care for severe localized pain, fever, or vomiting'],
      chatPrompt: 'I have burning acidity and upper stomach pain. How do I relieve it safely and rule out ulcer or cardiac pain?',
      triageTrigger: 'Severe stomach pain and burning acidity'
    },
    {
      id: 'dehydration-vomiting',
      title: 'Dehydration & Vomiting',
      category: 'general',
      severity: 'moderate',
      icon: '💧',
      summary: 'Repeated vomiting or loose motions with dry mouth, dark urine, or weakness.',
      feelsLike: 'Dry tongue, sunken tired eyes, dizziness on standing, and inability to keep large drinks down.',
      commonCauses: ['Acute gastroenteritis / food poisoning', 'Heat exhaustion', 'Migraine or severe infection'],
      redFlags: ['No urine for > 8 hours or very dark urine', 'Unable to keep even small sips of ORS down for 12+ hours', 'Blood in vomit/stool, high fever, or confusion'],
      firstSteps: ['Take small frequent sips of WHO ORS (1–2 teaspoons every 5 mins)', 'Avoid sugary sodas, milk, and heavy food until vomiting settles', 'Seek medical care for IV fluids if ORS cannot be kept down'],
      chatPrompt: 'I have vomiting and signs of dehydration. How do I rehydrate safely with ORS and when is an IV drip needed?',
      triageTrigger: 'Repeated vomiting and dehydration weakness'
    }
  ];

  // Symptom illustrations shipped in frontend/assets/*.svg, served by
  // api/index.py at /assets/<file>. Symptoms without a mapped illustration
  // keep their emoji icon. Every <img> has an emoji fallback (onerror).
  const SYMPTOM_IMAGE_MAP = {
    'thunderclap-headache': '/assets/headache.svg',
    'migraine-headache': '/assets/headache.svg',
    'tension-headache': '/assets/headache.svg',
    'chest-pain-pressure': '/assets/chest-pain.svg',
    'severe-breathing-difficulty': '/assets/shortness-breath.svg',
    'fainting-blackout': '/assets/dizziness.svg',
    'vertigo-spinning': '/assets/dizziness.svg',
    'dizziness-on-standing': '/assets/dizziness.svg',
    'sudden-numbness-tingling': '/assets/numbness.svg',
    'burning-feet-neuropathy': '/assets/numbness.svg',
    'seizure-fits-warning': '/assets/seizure.svg',
    'sudden-confusion-memory-fog': '/assets/memory-loss.svg',
    'dengue-warning-signs': '/assets/joint-pain.svg',
    'persistent-cough-cold': '/assets/cough.svg',
    'sciatica-leg-nerve-pain': '/assets/back-pain.svg',
    'lower-back-slipped-disc': '/assets/back-pain.svg',
    'acidity-stomach-pain': '/assets/abdominal-pain.svg',
    'dehydration-vomiting': '/assets/nausea.svg'
  };

  let _activeCategory = 'all';
  let _searchQuery = '';
  let _expandedId = null;
  let _initialized = false;

  function esc(str) {
    if (typeof globalScope.sanitizeHTML === 'function') return globalScope.sanitizeHTML(str);
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getActiveLang() {
    if (globalScope.NBLanguage && typeof globalScope.NBLanguage.getUiLang === 'function') {
      const l = globalScope.NBLanguage.getUiLang();
      if (l === 'hi' || l === 'as' || l === 'en') return l;
    }
    return 'en';
  }

  function getUiStrings(lang) {
    const code = (lang && UI_I18N[lang]) ? lang : getActiveLang();
    return UI_I18N[code] || UI_I18N.en;
  }

  function getCatalog() {
    return SYMPTOMS_CATALOG.slice();
  }

  function getCategories(lang) {
    const ui = getUiStrings(lang);
    return CATEGORIES.map(c => ({
      id: c.id,
      icon: c.icon,
      label: ui.categories[c.id] || c.id
    }));
  }

  function filterSymptoms(query, category) {
    const q = String(query || '').trim().toLowerCase();
    const cat = String(category || 'all').trim().toLowerCase();
    return SYMPTOMS_CATALOG.filter(item => {
      if (cat && cat !== 'all' && item.category !== cat) return false;
      if (!q) return true;
      const haystack = [
        item.title,
        item.summary,
        item.feelsLike,
        item.category,
        item.severity,
        ...(item.commonCauses || []),
        ...(item.redFlags || [])
      ].join(' ').toLowerCase();
      return haystack.includes(q);
    });
  }

  function injectStyles() {
    if (typeof document === 'undefined') return;
    if (document.getElementById('nb-symptoms-gallery-styles')) return;
    const style = document.createElement('style');
    style.id = 'nb-symptoms-gallery-styles';
    style.textContent = `
      #galleryPanel {
        background: var(--nb-bg-primary, #ffffff);
        color: var(--nb-text-primary, #0f172a);
        box-sizing: border-box;
        overflow-x: hidden;
      }
      #galleryPanel:not(.open):not(.active-modal) {
        width: 0 !important;
        border-right: none !important;
        overflow: hidden !important;
      }
      #galleryPanel.open {
        width: min(410px, 94vw) !important;
        border-right: 1px solid var(--nb-border, #e2e8f0) !important;
        box-shadow: 4px 0 16px rgba(15, 23, 42, 0.08);
        height: 100vh;
        height: 100dvh;
        max-height: 100vh;
        max-height: 100dvh;
        overflow: hidden;
        display: flex;
        flex-direction: column;
      }
      #galleryPanel #galleryContent {
        flex: 1 1 auto;
        min-height: 0;
        display: flex;
        flex-direction: column;
        overflow: hidden;
      }
      @media (max-width: 768px) {
        #galleryPanel.active-modal {
          padding: 0 !important;
          width: min(94vw, 440px) !important;
          max-width: 94vw !important;
          max-height: 88vh !important;
          max-height: 88dvh !important;
          border-radius: 18px !important;
          overflow: hidden !important;
          display: flex !important;
          flex-direction: column !important;
        }
        #galleryPanel.active-modal #galleryContent {
          display: flex !important;
          flex-direction: column !important;
          flex: 1 1 auto !important;
          min-height: 0 !important;
          height: 100% !important;
          max-height: 88dvh !important;
          overflow: hidden !important;
        }
      }
      .nb-sg-shell {
        flex: 1 1 auto;
        min-height: 0;
        display: flex;
        flex-direction: column;
        width: 100%;
        max-width: 100%;
        box-sizing: border-box;
        height: 100%;
        overflow: hidden;
      }
      .nb-sg-header {
        position: sticky;
        top: 0;
        z-index: 4;
        background: linear-gradient(135deg, #1d4ed8 0%, #2563eb 60%, #0ea5e9 100%);
        color: #ffffff;
        padding: 14px 14px 12px;
        flex-shrink: 0;
      }
      .nb-sg-header-top {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 10px;
      }
      .nb-sg-title {
        margin: 0;
        font-size: 1.02rem;
        font-weight: 800;
        line-height: 1.25;
        color: #ffffff;
      }
      .nb-sg-subtitle {
        margin: 3px 0 0;
        font-size: 0.76rem;
        line-height: 1.35;
        color: rgba(255, 255, 255, 0.9);
      }
      .nb-sg-close {
        flex-shrink: 0;
        width: 44px;
        height: 44px;
        border-radius: 999px;
        border: 1px solid rgba(255, 255, 255, 0.35);
        background: rgba(255, 255, 255, 0.16);
        color: #ffffff;
        font-size: 1rem;
        font-weight: 700;
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        justify-content: center;
      }
      .nb-sg-controls {
        padding: 10px 12px 8px;
        background: var(--nb-bg-secondary, #f8fafc);
        border-bottom: 1px solid var(--nb-border, #e2e8f0);
        flex-shrink: 0;
        box-sizing: border-box;
      }
      .nb-sg-upload-btn {
        width: 100%;
        min-height: 40px;
        padding: 8px 12px;
        border: none;
        border-radius: 10px;
        background: linear-gradient(135deg, #059669 0%, #10b981 100%);
        color: #ffffff;
        font-weight: 700;
        font-size: 0.82rem;
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 6px;
        margin-bottom: 9px;
        box-shadow: 0 2px 8px rgba(16, 185, 129, 0.25);
      }
      .nb-sg-search-row {
        display: flex;
        align-items: center;
        gap: 6px;
        background: var(--nb-bg-primary, #ffffff);
        border: 1px solid var(--nb-border, #cbd5e1);
        border-radius: 10px;
        padding: 4px 10px;
        margin-bottom: 9px;
      }
      .nb-sg-search-input {
        flex: 1;
        min-width: 0;
        border: none;
        outline: none;
        background: transparent;
        color: var(--nb-text-primary, #0f172a);
        font-size: 0.86rem;
        padding: 5px 0;
      }
      .nb-sg-search-clear {
        border: none;
        background: transparent;
        color: #64748b;
        cursor: pointer;
        font-size: 0.9rem;
        padding: 2px 4px;
      }
      .nb-sg-pills {
        display: flex;
        flex-wrap: nowrap;
        gap: 6px;
        overflow-x: auto;
        overflow-y: hidden;
        padding-bottom: 4px;
        max-width: 100%;
        scrollbar-width: none;
        -webkit-overflow-scrolling: touch;
      }
      .nb-sg-pills::-webkit-scrollbar { display: none; }
      .nb-sg-pill {
        flex: 0 0 auto;
        white-space: nowrap;
        min-height: 40px;
        padding: 5px 12px;
        border-radius: 999px;
        border: 1px solid var(--nb-border, #cbd5e1);
        background: var(--nb-bg-primary, #ffffff);
        color: var(--nb-text-secondary, #334155);
        font-size: 0.76rem;
        font-weight: 600;
        cursor: pointer;
        transition: background 0.15s, color 0.15s, border-color 0.15s;
      }
      .nb-sg-pill.is-active {
        background: #2563eb;
        border-color: #2563eb;
        color: #ffffff;
      }
      .nb-sg-pill[data-cat="emergency"].is-active {
        background: #dc2626;
        border-color: #dc2626;
        color: #ffffff;
      }
      .nb-sg-body {
        flex: 1 1 auto;
        min-height: 0;
        overflow-y: auto;
        overflow-x: hidden;
        -webkit-overflow-scrolling: touch;
        overscroll-behavior: contain;
        padding: 10px 12px 18px;
        box-sizing: border-box;
      }
      .nb-sg-meta-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: 0.74rem;
        color: var(--nb-text-secondary, #64748b);
        margin-bottom: 8px;
      }
      .nb-sg-list {
        display: flex;
        flex-direction: column;
        gap: 9px;
      }
      .nb-sg-card {
        background: var(--nb-bg-primary, #ffffff);
        border: 1px solid var(--nb-border, #e2e8f0);
        border-radius: 14px;
        overflow: hidden;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
        transition: border-color 0.15s, box-shadow 0.15s;
      }
      .nb-sg-card.is-expanded {
        border-color: #3b82f6;
        box-shadow: 0 2px 8px rgba(37, 99, 235, 0.10);
      }
      .nb-sg-card-head {
        width: 100%;
        text-align: left;
        border: none;
        background: transparent;
        padding: 11px 12px;
        cursor: pointer;
        display: flex;
        align-items: flex-start;
        gap: 10px;
        color: inherit;
        font: inherit;
      }
      .nb-sg-icon {
        width: 44px;
        height: 44px;
        border-radius: 12px;
        background: var(--nb-accent-light, #eff6ff);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
        flex-shrink: 0;
        overflow: hidden;
      }
      .nb-sg-icon.has-img .nb-sg-icon-fallback { display: none; }
      .nb-sg-icon-img {
        width: 28px;
        height: 28px;
        display: block;
        object-fit: contain;
      }
      .nb-sg-detail-img {
        display: block;
        width: 100%;
        height: 96px;
        object-fit: contain;
        box-sizing: border-box;
        padding: 10px;
        margin-top: 10px;
        background: var(--nb-bg-secondary, #f8fafc);
        border: 1px solid var(--nb-border, #e2e8f0);
        border-radius: 14px;
      }
      .nb-sg-card[data-severity="emergency"] .nb-sg-icon { background: #fef2f2; }
      .nb-sg-card[data-severity="moderate"] .nb-sg-icon { background: #fffbeb; }
      .nb-sg-card[data-severity="mild"] .nb-sg-icon { background: #f0fdf4; }
      .nb-sg-card-main {
        flex: 1;
        min-width: 0;
      }
      .nb-sg-card-title-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 6px;
        flex-wrap: wrap;
      }
      .nb-sg-card-title {
        font-size: 0.88rem;
        font-weight: 700;
        color: var(--nb-text-primary, #0f172a);
        line-height: 1.25;
      }
      .nb-sg-badge {
        font-size: 0.67rem;
        font-weight: 700;
        padding: 2px 7px;
        border-radius: 999px;
        white-space: nowrap;
      }
      .nb-sg-badge-mild { background: #dcfce7; color: #166534; }
      .nb-sg-badge-moderate { background: #fef3c7; color: #92400e; }
      .nb-sg-badge-emergency { background: #fee2e2; color: #991b1b; }
      .nb-sg-summary {
        margin: 4px 0 0;
        font-size: 0.78rem;
        color: var(--nb-text-secondary, #475569);
        line-height: 1.35;
      }
      .nb-sg-chevron {
        font-size: 0.78rem;
        color: #64748b;
        margin-top: 2px;
        flex-shrink: 0;
      }
      .nb-sg-details {
        padding: 0 12px 12px;
        border-top: 1px dashed var(--nb-border, #e2e8f0);
        font-size: 0.79rem;
        line-height: 1.45;
      }
      .nb-sg-sec {
        margin-top: 9px;
      }
      .nb-sg-sec-label {
        font-weight: 700;
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: 0.02em;
        color: #1e40af;
        margin-bottom: 3px;
      }
      .nb-sg-sec-label.is-red { color: #b91c1c; }
      .nb-sg-sec-label.is-green { color: #047857; }
      .nb-sg-ul {
        margin: 0;
        padding-left: 16px;
      }
      .nb-sg-ul li { margin: 2px 0; }
      .nb-sg-actions {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 8px;
        margin-top: 12px;
      }
      .nb-sg-btn-ask, .nb-sg-btn-check {
        min-height: 44px;
        padding: 8px 10px;
        border-radius: 10px;
        font-size: 0.8rem;
        font-weight: 700;
        cursor: pointer;
        border: none;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 5px;
      }
      .nb-sg-btn-ask {
        background: #2563eb;
        color: #ffffff;
      }
      .nb-sg-btn-check {
        background: #eef2ff;
        color: #3730a3;
        border: 1px solid #c7d2fe;
      }
      .nb-sg-empty {
        text-align: center;
        padding: 24px 12px;
        font-size: 0.84rem;
        color: var(--nb-text-secondary, #64748b);
      }
      [data-theme="dark"] #galleryPanel,
      [data-theme="dark"] .nb-sg-controls,
      [data-theme="dark"] .nb-sg-body {
        background: var(--nb-bg-secondary, #0f172a) !important;
        color: var(--nb-text-primary, #f1f5f9) !important;
      }
      [data-theme="dark"] .nb-sg-card,
      [data-theme="dark"] .nb-sg-search-row,
      [data-theme="dark"] .nb-sg-pill:not(.is-active) {
        background: var(--nb-bg-tertiary, #1e293b) !important;
        border-color: var(--nb-border, #334155) !important;
        color: var(--nb-text-primary, #f1f5f9) !important;
      }
      [data-theme="dark"] .nb-sg-icon { background: var(--nb-accent-light, rgba(37, 99, 235, 0.2)) !important; }
      [data-theme="dark"] .nb-sg-card[data-severity="emergency"] .nb-sg-icon { background: rgba(220, 38, 38, 0.22) !important; }
      [data-theme="dark"] .nb-sg-card[data-severity="moderate"] .nb-sg-icon { background: rgba(217, 119, 6, 0.22) !important; }
      [data-theme="dark"] .nb-sg-card[data-severity="mild"] .nb-sg-icon { background: rgba(22, 163, 74, 0.22) !important; }
      [data-theme="dark"] .nb-sg-card-title { color: #f8fafc !important; }
      [data-theme="dark"] .nb-sg-summary { color: #cbd5e1 !important; }
      [data-theme="dark"] .nb-sg-sec-label { color: #93c5fd !important; }
      [data-theme="dark"] .nb-sg-sec-label.is-red { color: #fca5a5 !important; }
      [data-theme="dark"] .nb-sg-sec-label.is-green { color: #6ee7b7 !important; }
      [data-theme="dark"] .nb-sg-btn-check {
        background: #312e81 !important;
        color: #e0e7ff !important;
        border-color: #4f46e5 !important;
      }
    `;
    document.head.appendChild(style);
  }

  function closeAllDrawers() {
    if (typeof globalScope.closeGallery === 'function') {
      globalScope.closeGallery();
    } else {
      closeGallery();
    }
    if (typeof globalScope.closeSidebar === 'function') {
      globalScope.closeSidebar();
    }
    if (typeof globalScope.closeMobilePanels === 'function') {
      globalScope.closeMobilePanels();
    }
  }

  function askAI(symptomId) {
    const item = SYMPTOMS_CATALOG.find(s => s.id === symptomId);
    if (!item || typeof document === 'undefined') return false;
    closeAllDrawers();
    const input = document.getElementById('userInput');
    if (input) {
      input.value = item.chatPrompt;
      input.dispatchEvent(new Event('input', { bubbles: true }));
      if (typeof globalScope.sendMessage === 'function') {
        setTimeout(() => globalScope.sendMessage(), 50);
      } else {
        input.focus();
      }
    }
    return true;
  }

  function startGuidedCheck(symptomId) {
    const item = SYMPTOMS_CATALOG.find(s => s.id === symptomId);
    if (!item || typeof document === 'undefined') return false;
    closeAllDrawers();

    const mode = (globalScope.NBLanguage && typeof globalScope.NBLanguage.getMode === 'function')
      ? globalScope.NBLanguage.getMode()
      : 'auto';

    if (globalScope.LoopTriage && typeof globalScope.LoopTriage.onChatSubmit === 'function') {
      if (typeof globalScope.LoopTriage.resetSession === 'function') {
        globalScope.LoopTriage.resetSession();
      }
      const chatWindow = document.getElementById('chatWindow');
      if (chatWindow) {
        const userMsg = document.createElement('div');
        userMsg.className = 'user-msg';
        userMsg.textContent = item.triageTrigger;
        chatWindow.appendChild(userMsg);
        chatWindow.scrollTop = chatWindow.scrollHeight;
      }
      Promise.resolve(globalScope.LoopTriage.onChatSubmit(item.triageTrigger, mode)).then(res => {
        if (!res || !res.handled) {
          if (typeof globalScope.LoopTriage.startManualTriage === 'function') {
            globalScope.LoopTriage.startManualTriage(item.triageTrigger);
          }
        }
      }).catch(() => {
        if (typeof globalScope.LoopTriage.startManualTriage === 'function') {
          globalScope.LoopTriage.startManualTriage(item.triageTrigger);
        }
      });
      return true;
    }

    if (globalScope.LoopTriage && typeof globalScope.LoopTriage.startManualTriage === 'function') {
      globalScope.LoopTriage.startManualTriage(item.triageTrigger);
      return true;
    }

    return askAI(symptomId);
  }

  function renderCardsHtml(items, ui) {
    if (!items.length) {
      return `<div class="nb-sg-empty">${esc(ui.emptyState)}</div>`;
    }
    return items.map(item => {
      const expanded = _expandedId === item.id;
      const sevLabel = ui.severity[item.severity] || ui.severity.mild;
      const sevClass = `nb-sg-badge-${item.severity}`;
      const causesHtml = (item.commonCauses || []).map(c => `<li>${esc(c)}</li>`).join('');
      const flagsHtml = (item.redFlags || []).map(f => `<li>${esc(f)}</li>`).join('');
      const stepsHtml = (item.firstSteps || []).map(s => `<li>${esc(s)}</li>`).join('');
      const imgSrc = SYMPTOM_IMAGE_MAP[item.id] || '';
      const iconImg = imgSrc
        ? `<img class="nb-sg-icon-img" src="${esc(imgSrc)}" alt="" loading="lazy" decoding="async" onerror="this.style.display='none';this.parentElement.classList.remove('has-img')">`
        : '';
      const detailImg = (expanded && imgSrc)
        ? `<img class="nb-sg-detail-img" src="${esc(imgSrc)}" alt="${esc(item.title)} illustration" loading="lazy" decoding="async" onerror="this.remove()">`
        : '';
      return `
        <article class="nb-sg-card${expanded ? ' is-expanded' : ''}" data-symptom-id="${esc(item.id)}" data-category="${esc(item.category)}" data-severity="${esc(item.severity)}">
          <button type="button" class="nb-sg-card-head" data-action="toggle-card" data-id="${esc(item.id)}" aria-expanded="${expanded ? 'true' : 'false'}">
            <span class="nb-sg-icon${iconImg ? ' has-img' : ''}" aria-hidden="true"><span class="nb-sg-icon-fallback">${esc(item.icon)}</span>${iconImg}</span>
            <div class="nb-sg-card-main">
              <div class="nb-sg-card-title-row">
                <span class="nb-sg-card-title">${esc(item.title)}</span>
                <span class="nb-sg-badge ${sevClass}">${esc(sevLabel)}</span>
              </div>
              <p class="nb-sg-summary">${esc(item.summary)}</p>
            </div>
            <span class="nb-sg-chevron" aria-hidden="true">${expanded ? '▲' : '▼'}</span>
          </button>
          ${expanded ? `
            <div class="nb-sg-details">
              ${detailImg}
              <div class="nb-sg-sec">
                <div class="nb-sg-sec-label">${esc(ui.sections.feelsLike)}</div>
                <div>${esc(item.feelsLike)}</div>
              </div>
              <div class="nb-sg-sec">
                <div class="nb-sg-sec-label">${esc(ui.sections.commonCauses)}</div>
                <ul class="nb-sg-ul">${causesHtml}</ul>
              </div>
              <div class="nb-sg-sec">
                <div class="nb-sg-sec-label is-red">${esc(ui.sections.redFlags)}</div>
                <ul class="nb-sg-ul">${flagsHtml}</ul>
              </div>
              <div class="nb-sg-sec">
                <div class="nb-sg-sec-label is-green">${esc(ui.sections.firstSteps)}</div>
                <ul class="nb-sg-ul">${stepsHtml}</ul>
              </div>
              <div class="nb-sg-actions">
                <button type="button" class="nb-sg-btn-ask" data-action="ask-ai" data-id="${esc(item.id)}">💬 ${esc(ui.askAi)}</button>
                <button type="button" class="nb-sg-btn-check" data-action="guided-check" data-id="${esc(item.id)}">🩺 ${esc(ui.guidedCheck)}</button>
              </div>
            </div>
          ` : ''}
        </article>
      `;
    }).join('');
  }

  function renderListOnly(rootEl) {
    if (!rootEl) return;
    const ui = getUiStrings();
    const filtered = filterSymptoms(_searchQuery, _activeCategory);
    const countEl = rootEl.querySelector('#nbSgCount');
    const listEl = rootEl.querySelector('#nbSgList');
    if (countEl) countEl.textContent = ui.countLabel(filtered.length);
    if (listEl) listEl.innerHTML = renderCardsHtml(filtered, ui);
    rootEl.querySelectorAll('.nb-sg-pill').forEach(btn => {
      const active = btn.getAttribute('data-cat') === _activeCategory;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function render(containerEl) {
    if (typeof document === 'undefined') return;
    injectStyles();
    const target = containerEl || document.getElementById('galleryContent');
    if (!target) return;

    const ui = getUiStrings();
    const cats = getCategories();
    const filtered = filterSymptoms(_searchQuery, _activeCategory);

    target.innerHTML = `
      <div class="nb-sg-shell" id="nbSymptomsGalleryShell">
        <div class="nb-sg-header">
          <div class="nb-sg-header-top">
            <div>
              <h3 class="nb-sg-title">🩺 ${esc(ui.panelTitle)}</h3>
              <p class="nb-sg-subtitle">${esc(ui.panelSubtitle)}</p>
            </div>
            <button type="button" class="nb-sg-close" id="nbSgCloseBtn" aria-label="${esc(ui.closeLabel)}" title="${esc(ui.closeLabel)}">✕</button>
          </div>
        </div>
        <div class="nb-sg-controls">
          <button type="button" class="nb-sg-upload-btn" id="nbSgUploadBtn">⬆️ ${esc(ui.uploadBtn)}</button>
          <div class="nb-sg-search-row">
            <span aria-hidden="true">🔍</span>
            <input type="search" id="nbSgSearchInput" class="nb-sg-search-input" value="${esc(_searchQuery)}" placeholder="${esc(ui.searchPlaceholder)}" aria-label="${esc(ui.searchPlaceholder)}" autocomplete="off">
            <button type="button" id="nbSgClearSearch" class="nb-sg-search-clear" aria-label="${esc(ui.clearSearch)}" style="display:${_searchQuery ? 'inline-block' : 'none'};">✕</button>
          </div>
          <div class="nb-sg-pills" id="nbSgCategoryPills" role="tablist" aria-label="Symptom categories">
            ${cats.map(c => `
              <button type="button" class="nb-sg-pill${c.id === _activeCategory ? ' is-active' : ''}" data-cat="${esc(c.id)}" aria-pressed="${c.id === _activeCategory ? 'true' : 'false'}">${esc(c.icon)} ${esc(c.label)}</button>
            `).join('')}
          </div>
        </div>
        <div class="nb-sg-body" id="nbSgBody">
          <div class="nb-sg-meta-bar">
            <span id="nbSgCount">${esc(ui.countLabel(filtered.length))}</span>
          </div>
          <div class="nb-sg-list" id="nbSgList">
            ${renderCardsHtml(filtered, ui)}
          </div>
        </div>
      </div>
    `;

    const closeBtn = target.querySelector('#nbSgCloseBtn');
    if (closeBtn) closeBtn.addEventListener('click', () => closeGallery());

    const uploadBtn = target.querySelector('#nbSgUploadBtn');
    if (uploadBtn) {
      uploadBtn.addEventListener('click', () => {
        closeGallery();
        const fileInput = document.getElementById('fileUploadInput');
        if (fileInput) fileInput.click();
      });
    }

    const searchInput = target.querySelector('#nbSgSearchInput');
    const clearBtn = target.querySelector('#nbSgClearSearch');
    if (searchInput) {
      searchInput.addEventListener('input', (e) => {
        _searchQuery = e.target.value || '';
        if (clearBtn) clearBtn.style.display = _searchQuery ? 'inline-block' : 'none';
        renderListOnly(target);
      });
    }
    if (clearBtn && searchInput) {
      clearBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        _searchQuery = '';
        searchInput.value = '';
        clearBtn.style.display = 'none';
        renderListOnly(target);
        searchInput.focus();
      });
    }

    const pillsWrap = target.querySelector('#nbSgCategoryPills');
    if (pillsWrap) {
      pillsWrap.addEventListener('click', (e) => {
        const pill = e.target.closest('.nb-sg-pill');
        if (!pill) return;
        e.stopPropagation();
        _activeCategory = pill.getAttribute('data-cat') || 'all';
        renderListOnly(target);
      });
    }

    const listWrap = target.querySelector('#nbSgList');
    if (listWrap) {
      listWrap.addEventListener('click', (e) => {
        const askBtn = e.target.closest('[data-action="ask-ai"]');
        if (askBtn) {
          e.stopPropagation();
          askAI(askBtn.getAttribute('data-id'));
          return;
        }
        const checkBtn = e.target.closest('[data-action="guided-check"]');
        if (checkBtn) {
          e.stopPropagation();
          startGuidedCheck(checkBtn.getAttribute('data-id'));
          return;
        }
        const headBtn = e.target.closest('[data-action="toggle-card"]');
        if (headBtn) {
          e.stopPropagation();
          const id = headBtn.getAttribute('data-id');
          _expandedId = (_expandedId === id) ? null : id;
          renderListOnly(target);
        }
      });
    }
  }

  function toggleGallery() {
    const panel = document.getElementById('galleryPanel');
    const content = document.getElementById('galleryContent');
    if (!panel || !content) return;

    const isOpen = panel.classList.contains('open') || panel.classList.contains('active-modal');
    if (isOpen) {
      closeGallery();
      return;
    }

    if (typeof globalScope.closeChatHistory === 'function') globalScope.closeChatHistory();
    if (typeof globalScope.closeSidebar === 'function') globalScope.closeSidebar();

    render(content);
    if (typeof globalScope.innerWidth === 'number' && globalScope.innerWidth <= 768) {
      content.style.display = 'flex';
      if (typeof globalScope.openMobilePanel === 'function') {
        globalScope.openMobilePanel('galleryPanel');
      } else {
        panel.classList.add('active-modal');
      }
    } else {
      panel.classList.add('open');
      panel.style.width = 'min(410px, 94vw)';
      content.style.display = 'flex';
    }
  }

  function closeGallery() {
    if (typeof document === 'undefined') return;
    const panel = document.getElementById('galleryPanel');
    const content = document.getElementById('galleryContent');
    if (panel) {
      panel.classList.remove('open');
      panel.classList.remove('active-modal');
      panel.style.width = '0';
    }
    if (content) content.style.display = 'none';
    if (typeof globalScope.closeMobilePanels === 'function') globalScope.closeMobilePanels();
  }

  function showImageInfo(title) {
    const q = String(title || '').trim().toLowerCase();
    const match = SYMPTOMS_CATALOG.find(s =>
      s.id === q || s.title.toLowerCase().includes(q)
    );
    if (match) {
      _expandedId = match.id;
      _activeCategory = 'all';
      _searchQuery = '';
      toggleGallery();
    } else if (typeof globalScope.showAppNotification === 'function') {
      globalScope.showAppNotification(`${title}`, 'info');
    }
  }

  function init() {
    if (_initialized || typeof document === 'undefined') return;
    _initialized = true;
    injectStyles();
    const content = document.getElementById('galleryContent');
    if (content) render(content);
    if (typeof globalScope.addEventListener === 'function') {
      globalScope.addEventListener('nb:language-change', () => {
        const c = document.getElementById('galleryContent');
        if (c) render(c);
      });
    }
  }

  return {
    CATEGORIES,
    SYMPTOMS_CATALOG,
    UI_I18N,
    getCatalog,
    getCategories,
    getUiStrings,
    filterSymptoms,
    render,
    askAI,
    startGuidedCheck,
    toggleGallery,
    closeGallery,
    showImageInfo,
    init
  };
}));
