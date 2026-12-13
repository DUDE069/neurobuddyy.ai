"""Append missing Hinglish, Assamese-Roman, and short emergency variations to category5_questions.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


QA_FILES = [
    "category1_questions.json",
    "category2_questions.json",
    "category3_questions.json",
    "category4_questions.json",
    "category5_questions.json",
]

EXPANSION_ITEMS: list[dict[str, str]] = [
    # Assamese-Roman Fever (jor)
    {
        "question": "jor lagise",
        "answer": "Fever (jor) can occur with viral infections, dengue, malaria, or typhoid. Treatment & Solution: Rest, drink plenty of water or ORS, and use paracetamol as directed if safe. Seek urgent medical care or call 108 if fever exceeds 103 F, lasts over 3 days, or occurs with confusion, stiff neck, seizure, breathing difficulty, or rash.",
        "category": "fever and infections",
    },
    {
        "question": "mor jor uthi ase ki koru",
        "answer": "If you have a fever (jor), rest in a cool room, sip fluids or ORS regularly, and take paracetamol as directed if safe. Treatment & Solution: Monitor your temperature and watch for warning signs. Seek urgent care or call 108 if you have severe headache, stiff neck, confusion, breathlessness, persistent vomiting, or fever above 103 F.",
        "category": "fever and infections",
    },
    {
        "question": "jor aru mur bikhai",
        "answer": "Fever (jor) combined with headache (mur bikhai) can occur in viral illness or dengue, but with stiff neck or confusion it can signal meningitis. Treatment & Solution: Rest, hydrate with water or ORS, and arrange medical advice. Call 108 immediately if the headache is sudden and severe or accompanied by stiff neck, confusion, vomiting, or a non-fading rash.",
        "category": "fever and infections",
    },
    # Assamese-Roman Headache (mur bikhai / mur bikh)
    {
        "question": "mur bikhai",
        "answer": "Headache (mur bikhai) is commonly caused by tension, dehydration, eye strain, or migraine. Treatment & Solution: Rest in a quiet, dimly lit room, drink water, reduce screen exposure, and apply a cool or warm compress. Consult a doctor for recurring headaches, and call 108 immediately for sudden worst-ever headache, weakness, confusion, fever with stiff neck, or vision loss.",
        "category": "headache and migraine",
    },
    {
        "question": "mor mur bikh korise",
        "answer": "Head pain (mur bikh) may be due to migraine, stress, lack of sleep, or dehydration. Treatment & Solution: Hydrate well, rest away from bright lights, and avoid skipping meals. See a doctor if pain persists or worsens, and call 108 at once for sudden severe thunderclap pain, one-sided weakness, slurred speech, fever with stiff neck, or fainting.",
        "category": "headache and migraine",
    },
    {
        "question": "muror bikh aru matha ghurai",
        "answer": "Headache with dizziness (matha ghurai) can happen with dehydration, migraine, or blood pressure changes, and rarely stroke. Treatment & Solution: Sit or lie down safely, sip water or ORS, and avoid driving. Call 108 immediately if dizziness and headache come with double vision, one-sided weakness, slurred speech, confusion, or fainting.",
        "category": "headache and migraine",
    },
    # Assamese-Roman Dizziness / Seizure / Emergency
    {
        "question": "matha ghurai ase",
        "answer": "Dizziness or spinning (matha ghurai) can result from dehydration, low blood pressure, inner-ear vertigo, or low blood sugar. Treatment & Solution: Sit or lie down immediately, keep your head still, and sip water if fully alert. Call 108 right away if dizziness occurs with chest pain, face drooping, one-sided weakness, slurred speech, or fainting.",
        "category": "seizures and dizziness",
    },
    # Short Indian / Hinglish fragments & clinical queries
    {
        "question": "bukhar aur sir dard",
        "answer": "Fever (bukhar) with headache (sir dard) often occurs with viral infections, dehydration, or dengue, but severe pain with stiff neck can be serious. Treatment & Solution: Rest, drink water or ORS, and consult a doctor if symptoms last over 3 days. Call 108 immediately if there is stiff neck, confusion, repeated vomiting, seizures, or a non-fading rash.",
        "category": "fever and infections",
    },
    {
        "question": "bukhar kam karne ka tarika",
        "answer": "To safely reduce mild fever at home, rest, wear light clothes, drink water or ORS, and use paracetamol only as directed for age and weight. Treatment & Solution: Lukewarm sponging helps comfort; avoid ice-cold baths or alcohol rubs. Seek urgent care or call 108 for fever above 103 F, confusion, stiff neck, breathlessness, seizure, or persistent vomiting.",
        "category": "fever and infections",
    },
    {
        "question": "chakkar",
        "answer": "Dizziness (chakkar) can occur from dehydration, standing up too quickly, inner-ear vertigo, or low blood sugar. Treatment & Solution: Sit or lie down safely until spinning stops, hydrate with water or ORS, and avoid sudden head movements. Call 108 immediately if chakkar is accompanied by one-sided weakness, slurred speech, double vision, chest pain, or fainting.",
        "category": "seizures and dizziness",
    },
    {
        "question": "bp high hone par kya kare",
        "answer": "Very high blood pressure can raise the risk of stroke or heart emergency, especially if accompanied by symptoms. Treatment & Solution: Sit calmly, rest, recheck your reading, and do not take extra unprescribed tablets to drop BP suddenly. Call 108 immediately if high BP occurs with severe headache, chest pain, breathlessness, confusion, face drooping, or one-sided weakness.",
        "category": "stroke and emergency",
    },
    {
        "question": "bp high",
        "answer": "High blood pressure (hypertension) is the leading preventable risk factor for brain stroke and heart disease. Treatment & Solution: Take prescribed BP medicines regularly, limit salt, and monitor readings at home. Call 108 immediately if a high BP spike is accompanied by chest pain, severe headache, vision changes, confusion, slurred speech, or arm/leg weakness.",
        "category": "stroke and emergency",
    },
    {
        "question": "sugar low hone par kya kare",
        "answer": "Low blood sugar (hypoglycemia) causes sweating, shakiness, dizziness, confusion, and possible fainting. Treatment & Solution: If the person is awake and can swallow safely, give fast-acting sugar such as glucose tablets, fruit juice, or sugar water immediately. If unconscious or drowsy, put nothing in the mouth, turn them on their side, and call 108 immediately.",
        "category": "seizures and dizziness",
    },
    {
        "question": "sugar low",
        "answer": "Low blood sugar can quickly become dangerous if untreated, especially for people taking insulin or diabetes tablets. Treatment & Solution: Check blood glucose if possible and give 15 g of fast-acting sugar (glucose, juice, or candy) while the person is alert, then recheck in 15 minutes. Call 108 immediately if confusion, seizures, or unconsciousness occur.",
        "category": "seizures and dizziness",
    },
    {
        "question": "seene mein dard aur saans phoolna",
        "answer": "Chest pain (seene mein dard) with shortness of breath (saans phoolna) is a potential heart or lung emergency. Treatment & Solution: Stop all exertion, sit or rest comfortably, loosen tight clothing, and do not drive yourself. Call 108 immediately, especially if pain spreads to the arm, jaw, or back or comes with sweating or dizziness.",
        "category": "stroke and emergency",
    },
    {
        "question": "saans phool rahi hai",
        "answer": "Sudden breathlessness (saans phoolna) can indicate a serious cardiac, respiratory, or allergic emergency. Treatment & Solution: Sit upright, stay calm, loosen tight clothing around the neck/chest, and use prescribed rescue inhalers if you have asthma. Call 108 immediately if breathing difficulty is sudden, severe, or occurs with chest pain, blue lips, or confusion.",
        "category": "stroke and emergency",
    },
    {
        "question": "behosh ho gaya kya kare",
        "answer": "If someone suddenly faints or becomes unconscious (behosh), check responsiveness and normal breathing right away. Treatment & Solution: Lay them flat, raise the legs slightly if breathing normally, or place them in the side recovery position if drowsy or vomiting; give nothing by mouth. Call 108 immediately if they do not wake within one minute, are not breathing normally, or have chest pain or injury.",
        "category": "seizures and dizziness",
    },
    {
        "question": "muh tedha ho gaya",
        "answer": "Sudden facial drooping or a crooked mouth (muh tedha) is a major BE-FAST warning sign of brain stroke. Treatment & Solution: Note the exact time symptoms started, keep the person resting with head slightly elevated, and give no food, water, or aspirin. Call 108 immediately and transport to a stroke-ready emergency hospital without waiting.",
        "category": "stroke and emergency",
    },
    {
        "question": "haath kaamp raha hai",
        "answer": "Hand shaking or tremors (haath kaampna) can result from stress, excess caffeine, low blood sugar, thyroid issues, or neurological conditions like essential tremor or Parkinson's. Treatment & Solution: Rest, reduce caffeine, check sugar if diabetic, and consult a doctor if persistent. Call 108 immediately if shaking starts suddenly with one-sided weakness, slurred speech, or confusion.",
        "category": "nerve and cognitive symptoms",
    },
    {
        "question": "lakwa",
        "answer": "Stroke (lakwa) happens when blood flow to part of the brain is blocked or a blood vessel bleeds, requiring emergency treatment within minutes. Treatment & Solution: Remember FAST — Face drooping, Arm weakness, Speech difficulty, Time to call 108. Keep the person safe, give nothing by mouth, note when they were last normal, and call 108 immediately.",
        "category": "stroke and emergency",
    },
    {
        "question": "mirgi",
        "answer": "A seizure (mirgi) causes sudden shaking, stiffening, or loss of awareness from abnormal brain electrical activity. Treatment & Solution: Clear hard objects, cushion the head, turn the person gently onto their side once shaking eases, and never restrain them or put a spoon/keys in their mouth. Call 108 immediately if a seizure lasts over 5 minutes, repeats, or is a first-ever episode.",
        "category": "seizures and dizziness",
    },
]


def expand_datasets(repo_root: Path) -> int:
    backend_dir = repo_root / "backend" / "data"
    api_dir = repo_root / "api" / "data"

    seen_questions: set[str] = set()
    max_id = 0
    for fn in QA_FILES:
        data = json.loads((backend_dir / fn).read_text(encoding="utf-8"))
        for row in data.get("questions", []):
            q = str(row.get("question", "")).strip().lower()
            if q:
                seen_questions.add(q)
            qid = row.get("id")
            if isinstance(qid, int) and qid > max_id:
                max_id = qid

    cat5_path_backend = backend_dir / "category5_questions.json"
    cat5_path_api = api_dir / "category5_questions.json"
    cat5_data = json.loads(cat5_path_backend.read_text(encoding="utf-8"))
    cat5_rows: list[dict[str, Any]] = cat5_data.get("questions", [])

    added = 0
    next_id = max_id + 1
    for item in EXPANSION_ITEMS:
        norm_q = item["question"].strip().lower()
        if norm_q in seen_questions:
            continue
        seen_questions.add(norm_q)
        cat5_rows.append(
            {
                "id": next_id,
                "question": item["question"].strip(),
                "answer": item["answer"].strip(),
                "category": item["category"].strip().lower(),
            }
        )
        next_id += 1
        added += 1

    payload = {"questions": cat5_rows}
    for out_path in (cat5_path_backend, cat5_path_api):
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

    print(f"Added {added} new Hinglish/Assamese-Roman/emergency entries to category5_questions.json.")
    print(f"category5_questions.json total: {len(cat5_rows)} entries (mirrored to backend/data & api/data).")
    return added


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    expand_datasets(repo_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
