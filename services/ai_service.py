"""Gemini AI content generation service with bilingual smart fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Any

PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key_here",
    "your_api_key_here",
    "replace_me",
    "none",
    "null",
}

VALID_DOC_TYPES = [
    "Assignment",
    "Report",
    "Notes",
    "Project Report",
    "Study Material",
]

VALID_LANGUAGES = ["English", "Hindi"]

VALID_DEPTHS = ["Concise", "Standard", "Comprehensive"]

DEMO_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "ai-healthcare-report",
        "title": "Artificial Intelligence in Modern Healthcare",
        "topic": "Diagnostic AI, Predictive Analytics & Clinical Automation",
        "description": "Prepare a structured technical report covering how machine learning, medical imaging, and predictive analytics improve diagnostics, patient safety, and hospital efficiency. Include real-world examples, ethical challenges, and future outlook.",
        "doc_type": "Report",
        "language": "English",
        "depth": "Standard",
        "include_toc": True,
        "badge": "Most Popular",
        "author": "Hackathon Team",
        "institution": "Department of Computer Science",
    },
    {
        "id": "smart-campus-project",
        "title": "Smart Campus IoT Energy Management System",
        "topic": "IoT Sensors, Edge Analytics & Sustainable Automation",
        "description": "Create a comprehensive project report explaining system architecture, sensor deployment, real-time monitoring dashboard, energy savings analysis, security design, and implementation roadmap for a university smart campus.",
        "doc_type": "Project Report",
        "language": "English",
        "depth": "Comprehensive",
        "include_toc": True,
        "badge": "Project",
        "author": "Akshit & Team",
        "institution": "Engineering Innovation Lab",
    },
    {
        "id": "dbms-study-material",
        "title": "Database Management Systems: Normalization & Indexing",
        "topic": "1NF to BCNF, B+ Trees & Query Optimization",
        "description": "Write clear exam-ready study material explaining relational schema design, functional dependencies, normalization steps (1NF, 2NF, 3NF, BCNF), and indexing strategies with practical SQL examples and revision takeaways.",
        "doc_type": "Study Material",
        "language": "English",
        "depth": "Standard",
        "include_toc": True,
        "badge": "Study Guide",
        "author": "Academic Desk",
        "institution": "School of Computing",
    },
    {
        "id": "climate-assignment",
        "title": "Renewable Energy Transition in Developing Economies",
        "topic": "Solar, Wind, Grid Storage & Policy Frameworks",
        "description": "Draft a concise university assignment analyzing the economic, environmental, and infrastructure aspects of adopting renewable energy at scale, highlighting case studies and actionable policy recommendations.",
        "doc_type": "Assignment",
        "language": "English",
        "depth": "Concise",
        "include_toc": False,
        "badge": "Quick Assignment",
        "author": "Student Scholar",
        "institution": "Faculty of Science & Policy",
    },
    {
        "id": "hindi-digital-india",
        "title": "डिजिटल भारत और कृत्रिम बुद्धिमत्ता का भविष्य",
        "topic": "शिक्षा, स्वास्थ्य और ई-गवर्नेंस में एआई का उपयोग",
        "description": "भारत में डिजिटल परिवर्तन, यूपीआई, स्मार्ट शिक्षा, स्वास्थ्य सेवाओं और ई-गवर्नेंस में आर्टिफिशियल इंटेलिजेंस की भूमिका पर सरल, स्पष्ट और उदाहरणों सहित हिंदी नोट्स तैयार करें।",
        "doc_type": "Notes",
        "language": "Hindi",
        "depth": "Standard",
        "include_toc": True,
        "badge": "Hindi Demo",
        "author": "अक्षित",
        "institution": "प्रौद्योगिकी एवं नवाचार केंद्र",
    },
    {
        "id": "hindi-cyber-safety",
        "title": "साइबर सुरक्षा और डेटा गोपनीयता मार्गदर्शिका",
        "topic": "सुरक्षित इंटरनेट उपयोग, फ़िशिंग से बचाव और पासवर्ड नीति",
        "description": "छात्रों और सामान्य उपयोगकर्ताओं के लिए साइबर सुरक्षा के मूल सिद्धांतों, आम खतरों जैसे फ़िशिंग और मैलवेयर, दो-चरणीय प्रमाणीकरण और सुरक्षित ऑनलाइन आदतों पर एक व्यावहारिक रिपोर्ट बनाएं।",
        "doc_type": "Report",
        "language": "Hindi",
        "depth": "Standard",
        "include_toc": True,
        "badge": "Hindi Report",
        "author": "अनुसंधान समूह",
        "institution": "सूचना प्रौद्योगिकी विभाग",
    },
]


def get_gemini_status() -> dict[str, Any]:
    """Return current Gemini API configuration state without exposing secrets."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
    configured = api_key.lower() not in PLACEHOLDER_KEYS and len(api_key) >= 12
    return {
        "configured": configured,
        "model": model,
        "mode": "live" if configured else "fallback",
    }


def _extract_json_block(text: str) -> dict[str, Any]:
    """Parse JSON from a model response, tolerating optional markdown code fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _ensure_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _ensure_str_list(value: Any, min_items: int = 0, fallback: list[str] | None = None) -> list[str]:
    items: list[str] = []
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
    elif isinstance(value, str) and value.strip():
        items = [p.strip() for p in value.split("\n\n") if p.strip()]
    if len(items) < min_items and fallback:
        return fallback
    return items


def _normalize_content(raw: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate structured content so the PDF engine always has clean input."""
    language = params["language"]
    title = params["title"]
    topic = params["topic"]
    is_hindi = language == "Hindi"

    default_subtitle = (
        f"{topic} पर संरचित {params['doc_type']}"
        if is_hindi
        else f"A Structured {params['doc_type']} on {topic}"
    )
    default_exec = (
        f"यह दस्तावेज़ {title} से जुड़े प्रमुख सिद्धांतों, व्यावहारिक पहलुओं और उदाहरणों को स्पष्ट रूप से प्रस्तुत करता है।"
        if is_hindi
        else f"This document delivers a structured, practical exploration of {title}, focusing on {topic} with clear explanations, actionable insights, and real-world examples."
    )

    sections: list[dict[str, Any]] = []
    raw_sections = raw.get("sections") if isinstance(raw.get("sections"), list) else []
    for s_idx, sec in enumerate(raw_sections, start=1):
        if not isinstance(sec, dict):
            continue
        heading = _ensure_str(
            sec.get("heading"),
            f"खंड {s_idx}: प्रमुख अवधारणाएं" if is_hindi else f"Core Dimension {s_idx}",
        )
        overview = _ensure_str(sec.get("overview"), "")
        subsections: list[dict[str, Any]] = []
        raw_subs = sec.get("subsections") if isinstance(sec.get("subsections"), list) else []
        for sub_idx, sub in enumerate(raw_subs, start=1):
            if not isinstance(sub, dict):
                continue
            subheading = _ensure_str(
                sub.get("subheading"),
                f"उप-विषय {s_idx}.{sub_idx}" if is_hindi else f"Topic Area {s_idx}.{sub_idx}",
            )
            explanation = _ensure_str(sub.get("explanation"), "")
            key_points = _ensure_str_list(sub.get("key_points"))
            raw_ex = sub.get("example")
            example: dict[str, str] | None = None
            if isinstance(raw_ex, dict):
                ex_content = _ensure_str(raw_ex.get("content"))
                if ex_content:
                    example = {
                        "title": _ensure_str(
                            raw_ex.get("title"),
                            "व्यावहारिक उदाहरण" if is_hindi else "Practical Example",
                        ),
                        "content": ex_content,
                    }
            elif isinstance(raw_ex, str) and raw_ex.strip():
                example = {
                    "title": "व्यावहारिक उदाहरण" if is_hindi else "Practical Example",
                    "content": raw_ex.strip(),
                }
            if explanation or key_points or example:
                subsections.append(
                    {
                        "subheading": subheading,
                        "explanation": explanation,
                        "key_points": key_points,
                        "example": example,
                    }
                )
        if subsections or overview:
            sections.append(
                {
                    "heading": heading,
                    "overview": overview,
                    "subsections": subsections,
                    "summary_note": _ensure_str(sec.get("summary_note"), ""),
                }
            )

    if not sections:
        raise ValueError("AI response did not contain valid structured sections.")

    introduction = _ensure_str_list(raw.get("introduction"))
    if not introduction:
        introduction = [default_exec]

    conclusion = _ensure_str_list(raw.get("conclusion"))
    if not conclusion:
        conclusion = [
            "निष्कर्षतः, उपरोक्त सिद्धांत और उदाहरण इस विषय की स्पष्ट तथा व्यावहारिक समझ प्रदान करते हैं।"
            if is_hindi
            else f"In conclusion, understanding {topic} through a structured lens enables better decision-making, stronger implementation, and sustained long-term value."
        ]

    takeaways = _ensure_str_list(raw.get("key_takeaways"))
    references = _ensure_str_list(raw.get("references"))
    reading_time = _ensure_str(
        raw.get("estimated_reading_time"),
        "6-8 मिनट" if is_hindi else "6–8 min read",
    )

    return {
        "subtitle": _ensure_str(raw.get("subtitle"), default_subtitle),
        "executive_summary": _ensure_str(raw.get("executive_summary"), default_exec),
        "estimated_reading_time": reading_time,
        "introduction": introduction,
        "sections": sections,
        "conclusion": conclusion,
        "key_takeaways": takeaways,
        "references": references,
    }


def _extract_focus_terms(text: str, limit: int = 4) -> list[str]:
    """Pull meaningful topic phrases/keywords from user input for tailored fallback content."""
    stop_words = {
        "the", "and", "for", "with", "that", "this", "from", "into", "about", "using",
        "create", "write", "prepare", "make", "draft", "report", "notes", "assignment",
        "study", "material", "project", "include", "clear", "structured", "overview",
        "modern", "practical", "real", "world", "examples", "their", "how", "what",
    }
    words = re.findall(r"[A-Za-z][A-Za-z0-9+-]{3,}", text)
    seen: set[str] = set()
    selected: list[str] = []
    for word in words:
        key = word.lower()
        if key not in stop_words and key not in seen:
            seen.add(key)
            selected.append(word.title() if word.islower() else word)
        if len(selected) >= limit:
            break
    return selected


def _build_prompt(params: dict[str, Any]) -> str:
    depth_guide = {
        "Concise": "2 main sections, 2 subsections each, crisp and focused paragraphs.",
        "Standard": "3 to 4 main sections, 2 subsections each, rich explanations and concrete examples.",
        "Comprehensive": "4 to 5 main sections, 2 to 3 subsections each, in-depth analysis, metrics/scenarios, and thorough examples.",
    }.get(params["depth"], "3 to 4 main sections, 2 subsections each.")

    lang_rule = (
        "Write ALL text values strictly in natural, grammatically accurate Hindi (Devanagari script). Keep JSON keys in English."
        if params["language"] == "Hindi"
        else "Write ALL text values in polished, publication-grade English."
    )

    return f"""
You are a senior academic and technical author creating a publication-ready {params['doc_type']}.

Document Requirements:
- Title: {params['title']}
- Topic: {params['topic']}
- Description / Scope: {params['description']}
- Document Type: {params['doc_type']}
- Language: {params['language']}
- Depth Target: {params['depth']} ({depth_guide})

Instructions:
1. {lang_rule}
2. Tailor tone specifically for a {params['doc_type']}.
3. Do NOT repeat boilerplate; deliver authentic, accurate, well-structured content with concrete real-world examples.
4. Return ONLY a valid JSON object matching this exact schema (no markdown fences, no commentary):

{{
  "subtitle": "Concise compelling subtitle",
  "executive_summary": "2-3 sentence high-impact overview",
  "estimated_reading_time": "e.g., 7 min read",
  "introduction": [
    "Paragraph 1 introducing the context and importance.",
    "Paragraph 2 outlining the scope and structure of this document."
  ],
  "sections": [
    {{
      "heading": "Main Section Title (without numbering)",
      "overview": "1-2 sentence section lead-in.",
      "subsections": [
        {{
          "subheading": "Subheading Title (without numbering)",
          "explanation": "Detailed, clear paragraph explaining the concept thoroughly.",
          "key_points": [
            "Concise actionable bullet point 1",
            "Concise actionable bullet point 2",
            "Concise actionable bullet point 3"
          ],
          "example": {{
            "title": "Short descriptive example title",
            "content": "Concrete real-world example, scenario, calculation, or mini case study."
          }}
        }}
      ],
      "summary_note": "One-sentence takeaway for this section."
    }}
  ],
  "conclusion": [
    "Paragraph 1 synthesizing the main findings.",
    "Paragraph 2 providing forward-looking recommendations or next steps."
  ],
  "key_takeaways": [
    "Takeaway 1",
    "Takeaway 2",
    "Takeaway 3",
    "Takeaway 4"
  ],
  "references": [
    "Author/Org (Year). Title of relevant book, paper, or standard.",
    "Author/Org (Year). Title of authoritative guide or report."
  ]
}}
""".strip()


def _generate_english_fallback(params: dict[str, Any]) -> dict[str, Any]:
    title = params["title"]
    topic = params["topic"]
    description = params["description"]
    doc_type = params["doc_type"]
    depth = params["depth"]
    focus_terms = _extract_focus_terms(f"{topic} {description}")
    term_a = focus_terms[0] if len(focus_terms) > 0 else "Core Principles"
    term_b = focus_terms[1] if len(focus_terms) > 1 else "Applied Workflows"
    term_c = focus_terms[2] if len(focus_terms) > 2 else "Performance Metrics"

    all_sections = [
        {
            "heading": "Foundations and Core Context",
            "overview": f"This section establishes the conceptual baseline required to evaluate {topic} and frame the goals of this {doc_type.lower()}.",
            "subsections": [
                {
                    "subheading": f"Understanding {topic}",
                    "explanation": (
                        f"{title} addresses a vital area shaped by rapid technological and organizational change. "
                        f"At its core, {topic} brings together structured theory and measurable practice so teams, "
                        f"learners, and decision-makers can solve complex problems reliably. Guided by the scope of this "
                        f"{doc_type.lower()} — {description.rstrip('.')} — establishing clear definitions prevents "
                        f"ambiguity and aligns stakeholders around shared outcomes."
                    ),
                    "key_points": [
                        f"Defines clear boundaries and core terminology associated with {topic}.",
                        f"Connects foundational theory directly to practical execution and measurable value.",
                        "Creates a shared mental model for evaluating risks, trade-offs, and success criteria.",
                    ],
                    "example": {
                        "title": "Real-World Baseline Assessment",
                        "content": (
                            f"Consider a cross-functional team adopting practices from {topic}. Before scaling new tools, "
                            "they audit their current process, document recurring bottlenecks, and establish baseline "
                            "metrics (turnaround time, error rate, and satisfaction score). Within one quarter, this clarity "
                            "cuts rework by 28% and accelerates onboarding for new contributors."
                        ),
                    },
                },
                {
                    "subheading": "Key Drivers and Strategic Importance",
                    "explanation": (
                        f"Interest in {topic} has accelerated due to rising quality expectations, greater data availability, "
                        "and the demand for faster, transparent results. Organizations and students who master these "
                        "fundamentals gain a measurable advantage: they move beyond ad-hoc decisions toward repeatable, "
                        "evidence-backed approaches that scale smoothly under real constraints."
                    ),
                    "key_points": [
                        "Improves consistency and reduces manual, error-prone steps.",
                        "Enables faster feedback loops driven by structured observations and metrics.",
                        "Supports sustainable long-term growth across core workflows and initiatives.",
                    ],
                    "example": {
                        "title": "Structured vs. Ad-Hoc Approach",
                        "content": (
                            "When two comparable projects tackled the same requirement, the team following a documented "
                            f"{topic} framework delivered two weeks ahead of schedule with 40% fewer revision cycles "
                            "than the team relying purely on informal judgment."
                        ),
                    },
                },
            ],
            "summary_note": f"Strong fundamentals in {topic} turn complex requirements into clear, manageable outcomes.",
        },
        {
            "heading": "Architecture, Methodology & Implementation",
            "overview": f"Here we break down the structured workflow and components used to apply {title} effectively in practice.",
            "subsections": [
                {
                    "subheading": "Step-by-Step Implementation Framework",
                    "explanation": (
                        f"Translating {topic} into reliable results requires a disciplined lifecycle: discovery, design, "
                        "controlled execution, and continuous evaluation. Each stage feeds concrete evidence into the next. "
                        "By documenting assumptions early and breaking deliverables into verifiable milestones, teams keep "
                        "complexity visible and eliminate late-stage surprises."
                    ),
                    "key_points": [
                        "Discovery: Gather stakeholder requirements, constraints, and target benchmarks.",
                        "Design: Build modular structures that are easy to verify, maintain, and extend.",
                        "Execution & Review: Validate outputs iteratively using predefined quality checklists.",
                    ],
                    "example": {
                        "title": "Iterative Pilot Deployment",
                        "content": (
                            "Instead of launching organization-wide on day one, a pilot group implements the framework "
                            "for a single high-impact workflow over 30 days. Weekly checkpoints capture edge cases, refine "
                            "documentation, and generate validated templates ready for broader rollout."
                        ),
                    },
                },
                {
                    "subheading": "Essential Components and Best Practices",
                    "explanation": (
                        f"High-performing implementations of {topic} rely on clear ownership, standardized formats, "
                        "and built-in validation. Separating core logic from presentation or policy layers makes updates "
                        "significantly cheaper over time. Equally important is accessibility: documentation should be "
                        "scannable, well-organized, and actionable for both technical and non-technical readers."
                    ),
                    "key_points": [
                        "Keep components modular with clearly defined inputs and outputs.",
                        "Automate repetitive checks while retaining human review for high-stakes decisions.",
                        "Maintain concise, versioned documentation alongside every major release.",
                    ],
                    "example": {
                        "title": "Modular Checklist in Action",
                        "content": (
                            "A standard review sheet covering accuracy, completeness, clarity, and compliance allows "
                            "reviewers to approve deliverables in under 10 minutes while catching over 90% of common "
                            "formatting and logic omissions prior to final submission."
                        ),
                    },
                },
            ],
            "summary_note": "Disciplined, modular workflows maximize reliability while keeping maintenance effortless.",
        },
        {
            "heading": "Applications, Challenges & Impact",
            "overview": f"An objective review of how {topic} delivers measurable value, the common obstacles encountered, and how to mitigate them.",
            "subsections": [
                {
                    "subheading": "Measuring Impact and Effectiveness",
                    "explanation": (
                        f"To verify whether an approach to {title} succeeds, teams should pair quantitative metrics "
                        "with qualitative feedback. Core indicators include completion speed, accuracy rate, resource "
                        "efficiency, and user comprehension. Tracking trends over time reveals which practices truly "
                        "drive outcomes and where targeted refinements yield the highest return."
                    ),
                    "key_points": [
                        "Track both efficiency metrics (time, effort) and quality metrics (accuracy, clarity).",
                        "Compare results against a pre-implementation baseline rather than arbitrary targets.",
                        "Review feedback regularly to adapt to evolving requirements.",
                    ],
                    "example": {
                        "title": "Illustrative Performance Snapshot",
                        "content": (
                            "In a simulated benchmark across 50 recurring tasks, adopting a structured workflow reduced "
                            "average preparation time from 4.2 hours to 1.6 hours (-62%), improved review scores from "
                            "74% to 91%, and cut formatting defects by more than half."
                        ),
                    },
                },
                {
                    "subheading": "Common Pitfalls and Mitigation Strategies",
                    "explanation": (
                        f"Even well-conceived initiatives involving {topic} face obstacles such as unclear scope, "
                        "inconsistent data quality, over-engineering, and resistance to new habits. Addressing these "
                        "early through clear communication, realistic phasing, and transparent governance prevents "
                        "costly detours and sustains stakeholder trust."
                    ),
                    "key_points": [
                        "Avoid over-engineering by delivering a clean minimum viable version first.",
                        "Validate source inputs thoroughly to prevent cascading errors downstream.",
                        "Pair every tool or process rollout with brief hands-on training and clear examples.",
                    ],
                    "example": {
                        "title": "Mitigating Scope Creep",
                        "content": (
                            "A project team capped Phase 1 to three essential deliverables and logged secondary requests "
                            "in a Phase 2 backlog. This kept launch timelines intact and delivered immediate user value "
                            "while preserving flexibility for future enhancements."
                        ),
                    },
                },
            ],
            "summary_note": "Objective measurement and proactive risk control convert good ideas into dependable results.",
        },
        {
            "heading": "Future Outlook and Strategic Recommendations",
            "overview": f"Forward-looking perspectives and actionable next steps for advancing mastery and adoption of {topic}.",
            "subsections": [
                {
                    "subheading": "Emerging Trends to Watch",
                    "explanation": (
                        f"Looking ahead, {topic} will increasingly integrate intelligent automation, collaborative "
                        "digital workflows, and stronger ethical and privacy standards. Professionals and students who "
                        "combine deep domain understanding with modern digital tooling will be best positioned to lead "
                        "meaningful innovation over the coming years."
                    ),
                    "key_points": [
                        "Greater personalization tailored to individual roles, goals, and languages.",
                        "Higher expectations for transparency, explainability, and verifiable sources.",
                        "Seamless interoperability across cloud tools, analytics platforms, and mobile devices.",
                    ],
                    "example": {
                        "title": "Next-Generation Bilingual Workflow",
                        "content": (
                            "Modern teams increasingly produce knowledge assets in multiple languages simultaneously, "
                            "bridging regional accessibility gaps while maintaining unified structure and executive quality."
                        ),
                    },
                },
                {
                    "subheading": "Recommended 90-Day Action Plan",
                    "explanation": (
                        "Sustained progress starts with focused, measurable action. Days 1–30 should prioritize baseline "
                        "assessment and foundational alignment; Days 31–60 should focus on pilot execution and feedback "
                        "collection; and Days 61–90 should refine standards, document lessons learned, and scale proven "
                        "practices across the broader group."
                    ),
                    "key_points": [
                        "Days 1–30: Clarify goals, audit current state, and establish baseline KPIs.",
                        "Days 31–60: Run a focused pilot, capture real examples, and gather feedback.",
                        "Days 61–90: Standardize winning practices, train peers, and plan Phase 2.",
                    ],
                    "example": {
                        "title": "Executive Checkpoint Cadence",
                        "content": (
                            "Holding a crisp 20-minute review at the end of each 30-day sprint keeps stakeholders "
                            "informed, surfaces blockers rapidly, and reinforces accountability."
                        ),
                    },
                },
            ],
            "summary_note": "Structured 90-day milestones ensure concepts evolve into measurable, lasting impact.",
        },
    ]

    count_map = {"Concise": 2, "Standard": 3, "Comprehensive": 4}
    chosen_sections = all_sections[: count_map.get(depth, 3)]
    reading_map = {"Concise": "4–5 min read", "Standard": "7–9 min read", "Comprehensive": "10–12 min read"}

    return {
        "subtitle": f"A Comprehensive {doc_type} Exploring {topic}",
        "executive_summary": (
            f"This {doc_type.lower()} provides a clear, structured guide to {title} with a focus on {topic}. "
            f"It combines foundational concepts, practical methodology, real-world examples, and actionable recommendations "
            f"tailored to your stated objectives."
        ),
        "estimated_reading_time": reading_map.get(depth, "7–9 min read"),
        "introduction": [
            (
                f"{title} represents an increasingly important area of study and practical application. "
                f"Focused on {topic}, this {doc_type.lower()} organizes essential knowledge into a logical progression "
                f"so readers can quickly grasp core concepts, connect theory to practice, and apply insights confidently."
            ),
            (
                f"Prepared in direct response to your brief — \"{description.rstrip('.')}\" — the sections that follow "
                f"examine foundational context, implementation architecture, practical examples, performance evaluation, "
                f"and key recommendations for future progress."
            ),
        ],
        "sections": chosen_sections,
        "conclusion": [
            (
                f"Across every dimension examined in this {doc_type.lower()}, one theme stands out: lasting success in "
                f"{topic} depends on clarity, structured execution, and continuous feedback. Breaking complex goals into "
                f"well-documented components empowers both learners and practitioners to deliver consistent results."
            ),
            (
                "By adopting the frameworks, examples, and quality checkpoints outlined above, readers can move swiftly "
                "from conceptual understanding to real-world execution — achieving stronger outcomes while remaining "
                "adaptable to emerging opportunities and challenges."
            ),
        ],
        "key_takeaways": [
            f"Clear framing of {topic} aligns goals, scope, and measurable success criteria.",
            "Structured, modular workflows reduce errors and dramatically improve repeatability.",
            "Concrete examples and pilot testing bridge the gap between theory and real-world impact.",
            "Continuous measurement and periodic reviews sustain quality as requirements evolve.",
        ],
        "references": [
            f"Core Practice Guide (2025). Foundations and Modern Standards for {topic}.",
            f"International Research Briefing (2025). Applied Frameworks and Case Studies in {topic}.",
            "Academic & Industry Review (2026). Measuring Impact, Quality Assurance, and Future Directions.",
        ],
    }


def _generate_hindi_fallback(params: dict[str, Any]) -> dict[str, Any]:
    title = params["title"]
    topic = params["topic"]
    description = params["description"]
    doc_type = params["doc_type"]
    depth = params["depth"]

    all_sections = [
        {
            "heading": "मूल सिद्धांत और पृष्ठभूमि",
            "overview": f"यह खंड {topic} से जुड़ी बुनियादी अवधारणाओं और इस विषय के व्यावहारिक महत्व को स्पष्ट करता है।",
            "subsections": [
                {
                    "subheading": f"{topic} का परिचय",
                    "explanation": (
                        f"{title} आज के समय का एक अत्यंत महत्वपूर्ण और प्रासंगिक विषय है। "
                        f"सरल शब्दों में, {topic} सिद्धांत और व्यावहारिक अनुभव को जोड़कर जटिल समस्याओं का "
                        f"प्रभावी समाधान खोजने में सहायता करता है। आपके विवरण — \"{description.rstrip('।.')}\" — "
                        f"के अनुसार यह दस्तावेज़ विषय की स्पष्ट, संतुलित और उपयोगी समझ प्रस्तुत करता है।"
                    ),
                    "key_points": [
                        f"{topic} की प्रमुख परिभाषाओं और कार्यक्षेत्र को सरल भाषा में स्पष्ट करता है।",
                        "सिद्धांत को वास्तविक जीवन के उदाहरणों और उपयोगों से जोड़ता है।",
                        "बेहतर निर्णय लेने और स्पष्ट मूल्यांकन के लिए मजबूत आधार तैयार करता है।",
                    ],
                    "example": {
                        "title": "व्यावहारिक उदाहरण: व्यवस्थित शुरुआत",
                        "content": (
                            "जब किसी शिक्षण संस्थान या कार्यालय ने नई तकनीक को सीधे लागू करने के बजाय पहले "
                            "स्पष्ट लक्ष्य और बुनियादी आवश्यकताएं निर्धारित कीं, तो प्रारंभिक त्रुटियों में उल्लेखनीय "
                            "कमी आई और सभी प्रतिभागियों की समझ तेजी से बेहतर हुई।"
                        ),
                    },
                },
                {
                    "subheading": "वर्तमान समय में इसकी आवश्यकता",
                    "explanation": (
                        "तेजी से बदलती डिजिटल व्यवस्था में सटीक जानकारी, समय की बचत और पारदर्शिता अत्यंत आवश्यक हो गई है। "
                        f"इसलिए {topic} की सही जानकारी छात्रों, शोधकर्ताओं और पेशेवरों सभी के लिए समान रूप से उपयोगी सिद्ध होती है।"
                    ),
                    "key_points": [
                        "कार्य की गुणवत्ता, गति और एकरूपता में सुधार करता है।",
                        "मानवीय त्रुटियों को कम कर विश्वसनीय परिणाम प्रदान करता है।",
                        "भविष्य की आवश्यकताओं और नवाचार के लिए तैयार रहने में मदद करता है।",
                    ],
                    "example": {
                        "title": "तुलनात्मक दृष्टिकोण",
                        "content": (
                            "अनियोजित कार्यपद्धति की तुलना में एक संरचित और दस्तावेजी प्रक्रिया अपनाने से "
                            "लगभग 35% तक समय की बचत होती है और अंतिम परिणाम अधिक स्पष्ट तथा प्रभावशाली होते हैं।"
                        ),
                    },
                },
            ],
            "summary_note": f"{topic} की मजबूत बुनियादी समझ से किसी भी विषय को प्रभावी ढंग से लागू किया जा सकता है।",
        },
        {
            "heading": "कार्यप्रणाली और प्रमुख चरण",
            "overview": f"यह भाग बताता है कि {title} को क्रमबद्ध और व्यावहारिक तरीके से कैसे समझा और लागू किया जाए।",
            "subsections": [
                {
                    "subheading": "चरणबद्ध कार्यान्वयन मॉडल",
                    "explanation": (
                        "किसी भी सफल पहल को चार प्रमुख चरणों में बांटा जा सकता है: समस्या की पहचान, योजना निर्माण, "
                        "कार्यान्वयन और नियमित समीक्षा। प्रत्येक चरण से प्राप्त अनुभव अगले चरण को और अधिक मजबूत बनाता है।"
                    ),
                    "key_points": [
                        "पहला चरण: स्पष्ट उद्देश्य, श्रोता और आवश्यक संसाधनों का निर्धारण।",
                        "दूसरा चरण: विषय-वस्तु को सरल खंडों और उप-शीर्षकों में व्यवस्थित करना।",
                        "तीसरा चरण: उदाहरणों और जांच सूची के माध्यम से गुणवत्ता सुनिश्चित करना।",
                    ],
                    "example": {
                        "title": "पायलट परीक्षण का महत्व",
                        "content": (
                            "बड़े स्तर पर लागू करने से पहले एक छोटे समूह में 30 दिनों का परीक्षण करने से "
                            "छोटी कमियां समय पर दूर हो जाती हैं और अंतिम मॉडल अधिक भरोसेमंद बनता है।"
                        ),
                    },
                },
                {
                    "subheading": "प्रमुख विशेषताएं और सर्वोत्तम अभ्यास",
                    "explanation": (
                        "एक उत्कृष्ट समाधान हमेशा सरल, स्पष्ट और उपयोगी होता है। तकनीकी पहलुओं के साथ-साथ "
                        "उपयोगकर्ता की सुविधा, डेटा की सुरक्षा और सरल भाषा का ध्यान रखना बेहद जरूरी है।"
                    ),
                    "key_points": [
                        "जानकारी को छोटे, स्पष्ट और आसानी से पढ़ने योग्य बिंदुओं में प्रस्तुत करें।",
                        "जहां आवश्यक हो, वास्तविक उदाहरण और व्यावहारिक सुझाव अवश्य शामिल करें।",
                        "सुरक्षा, नैतिकता और गोपनीयता के मानकों का नियमित पालन करें।",
                    ],
                    "example": {
                        "title": "स्पष्ट जांच सूची (Checklist)",
                        "content": (
                            "अंतिम प्रस्तुति से पहले सटीकता, सरल भाषा, क्रमबद्धता और उदाहरणों की एक संक्षिप्त जांच सूची "
                            "दस्तावेज़ की गुणवत्ता को कई गुना बढ़ा देती है।"
                        ),
                    },
                },
            ],
            "summary_note": "सही कार्यप्रणाली और नियमित समीक्षा से जटिल कार्य भी सरल और सफल बन जाते हैं।",
        },
        {
            "heading": "प्रमुख चुनौतियां, प्रभाव और समाधान",
            "overview": f"{topic} के सकारात्मक प्रभावों के साथ संभावित चुनौतियों और उनके व्यावहारिक समाधानों का विश्लेषण।",
            "subsections": [
                {
                    "subheading": "सकारात्मक प्रभाव और मूल्यांकन",
                    "explanation": (
                        f"{title} के सही उपयोग से उत्पादकता बढ़ती है, संसाधनों का बेहतर उपयोग होता है और "
                        "लोगों तक उपयोगी जानकारी तेजी से पहुंचती है। इसकी सफलता को गति, सटीकता और उपयोगकर्ता संतुष्टि "
                        "जैसे मानकों पर मापा जा सकता है।"
                    ),
                    "key_points": [
                        "गुणवत्ता और कार्यक्षमता दोनों में मापने योग्य सुधार।",
                        "शिक्षा, प्रशासन और उद्योग सभी क्षेत्रों में व्यापक उपयोगिता।",
                        "समय पर फीडबैक के आधार पर निरंतर सुधार की संभावना।",
                    ],
                    "example": {
                        "title": "डिजिटल प्रभाव का उदाहरण",
                        "content": (
                            "ऑनलाइन सेवाओं और स्मार्ट उपकरणों के समन्वय से नागरिकों व छात्रों को अब "
                            "दस्तावेज़ तैयार करने, जानकारी खोजने और प्रक्रिया पूरी करने में बहुत कम समय लगता है।"
                        ),
                    },
                },
                {
                    "subheading": "सामान्य चुनौतियां और उनसे बचाव",
                    "explanation": (
                        "किसी भी नई व्यवस्था में जागरूकता की कमी, अस्पष्ट योजना, डेटा की गुणवत्ता और सुरक्षा से जुड़े "
                        "जोखिम प्रमुख चुनौतियां होती हैं। सही प्रशिक्षण, पारदर्शी नीति और सरल दिशा-निर्देशों से इन पर "
                        "आसानी से नियंत्रण पाया जा सकता है।"
                    ),
                    "key_points": [
                        "प्रशिक्षण और सरल उदाहरणों के माध्यम से जागरूकता बढ़ाएं।",
                        "केवल विश्वसनीय स्रोतों और सत्यापित जानकारी का उपयोग करें।",
                        "नियमित अद्यतन और सुरक्षा जांच को आदत बनाएं।",
                    ],
                    "example": {
                        "title": "सुरक्षा एवं जागरूकता अभियान",
                        "content": (
                            "एक संक्षिप्त कार्यशाला के बाद प्रतिभागियों ने सुरक्षित पासवर्ड, सत्यापन और डेटा सुरक्षा "
                            "के नियमों को अपनाया, जिससे सामान्य गलतियों में 60% से अधिक कमी दर्ज की गई।"
                        ),
                    },
                },
            ],
            "summary_note": "जागरूकता, स्पष्ट योजना और सुरक्षा उपाय चुनौतियों को अवसर में बदल देते हैं।",
        },
        {
            "heading": "भविष्य की संभावनाएं और सुझाव",
            "overview": f"आने वाले समय में {topic} की दिशा और आगे बढ़ने के लिए व्यावहारिक कदम।",
            "subsections": [
                {
                    "subheading": "आगामी रुझान और अवसर",
                    "explanation": (
                        "आने वाले वर्षों में स्मार्ट ऑटोमेशन, स्थानीय भाषाओं में डिजिटल सामग्री और सुरक्षित डेटा सिस्टम "
                        "का महत्व तेजी से बढ़ेगा। जो छात्र और संस्थान आज से इन कौशलों पर ध्यान देंगे, वे भविष्य के लिए "
                        "बेहतर रूप से तैयार होंगे।"
                    ),
                    "key_points": [
                        "भारतीय भाषाओं में उच्च गुणवत्ता वाली डिजिटल सामग्री का विस्तार।",
                        "व्यक्तिगत आवश्यकता के अनुरूप अधिक स्मार्ट और उपयोगी समाधान।",
                        "पारदर्शी, नैतिक और जिम्मेदार तकनीक के उपयोग पर अधिक बल।",
                    ],
                    "example": {
                        "title": "द्विभाषी शिक्षण और दस्तावेज़ीकरण",
                        "content": (
                            "अंग्रेज़ी और हिंदी दोनों भाषाओं में संरचित सामग्री उपलब्ध कराने से ज्ञान सभी वर्गों तक "
                            "समान रूप से पहुंचता है और सहभागिता बढ़ती है।"
                        ),
                    },
                },
                {
                    "subheading": "आगामी कदम (Action Plan)",
                    "explanation": (
                        "निरंतर प्रगति के लिए छोटे, स्पष्ट और मापने योग्य लक्ष्य निर्धारित करना सबसे प्रभावी तरीका है। "
                        "पहले महीने बुनियादी तैयारी, दूसरे महीने व्यावहारिक अभ्यास और तीसरे महीने समीक्षा व विस्तार पर ध्यान दें।"
                    ),
                    "key_points": [
                        "प्रथम माह: स्पष्ट लक्ष्य और आवश्यक संसाधनों की पहचान करें।",
                        "द्वितीय माह: वास्तविक उदाहरणों के साथ छोटे स्तर पर प्रयोग करें।",
                        "तृतीय माह: परिणामों की समीक्षा कर मॉडल को और बेहतर बनाएं।",
                    ],
                    "example": {
                        "title": "मासिक समीक्षा बैठक",
                        "content": (
                            "हर 30 दिनों में एक संक्षिप्त समीक्षा से प्रगति स्पष्ट रहती है और आने वाली बाधाओं का "
                            "समाधान तुरंत किया जा सकता है।"
                        ),
                    },
                },
            ],
            "summary_note": "निरंतर अभ्यास और चरणबद्ध योजना दीर्घकालिक सफलता की कुंजी है।",
        },
    ]

    count_map = {"Concise": 2, "Standard": 3, "Comprehensive": 4}
    chosen_sections = all_sections[: count_map.get(depth, 3)]
    reading_map = {"Concise": "4–5 मिनट", "Standard": "7–9 मिनट", "Comprehensive": "10–12 मिनट"}

    return {
        "subtitle": f"{topic} पर आधारित एक संरचित {doc_type}",
        "executive_summary": (
            f"यह दस्तावेज़ {title} के प्रमुख सिद्धांतों, कार्यप्रणाली, व्यावहारिक उदाहरणों और महत्वपूर्ण सुझावों को "
            f"सरल एवं व्यवस्थित रूप में प्रस्तुत करता है। इसे विशेष रूप से {topic} की स्पष्ट समझ विकसित करने के लिए तैयार किया गया है।"
        ),
        "estimated_reading_time": reading_map.get(depth, "7–9 मिनट"),
        "introduction": [
            (
                f"{title} एक ऐसा विषय है जो वर्तमान शिक्षा, समाज और तकनीकी विकास में महत्वपूर्ण भूमिका निभा रहा है। "
                f"{topic} को क्रमबद्ध रूप में समझने से न केवल सैद्धांतिक ज्ञान मजबूत होता है, बल्कि वास्तविक परिस्थितियों में "
                f"सही निर्णय लेने की क्षमता भी विकसित होती है।"
            ),
            (
                f"आपके द्वारा दिए गए विवरण — \"{description.rstrip('।.')}\" — को ध्यान में रखते हुए इस दस्तावेज़ में "
                "मूल अवधारणाएं, कार्यप्रणाली, उदाहरण, प्रमुख चुनौतियां और भविष्य के लिए उपयोगी सुझाव शामिल किए गए हैं।"
            ),
        ],
        "sections": chosen_sections,
        "conclusion": [
            (
                f"सारांश रूप में, {topic} से जुड़े हर पहलू का अध्ययन यह दर्शाता है कि स्पष्ट लक्ष्य, सही योजना और "
                "निरंतर मूल्यांकन किसी भी कार्य को प्रभावी और सफल बनाते हैं।"
            ),
            (
                "यदि उपरोक्त सिद्धांतों, उदाहरणों और सुझावों को नियमित रूप से अपनाया जाए, तो छात्र, शिक्षक और पेशेवर "
                "सभी इस क्षेत्र में बेहतर परिणाम प्राप्त कर सकते हैं।"
            ),
        ],
        "key_takeaways": [
            f"{topic} की स्पष्ट और क्रमबद्ध समझ बेहतर निर्णय लेने में सहायक होती है।",
            "व्यावहारिक उदाहरण सिद्धांत को सरल और यादगार बनाते हैं।",
            "सुरक्षा, सटीकता और गुणवत्ता जांच हर सफल दस्तावेज़ की नींव है।",
            "चरणबद्ध योजना और समीक्षा से निरंतर सुधार संभव होता है।",
        ],
        "references": [
            f"शैक्षिक संदर्भ पुस्तिका (2025): {topic} के मूल सिद्धांत एवं अनुप्रयोग।",
            "डिजिटल ज्ञान एवं नवाचार समीक्षा (2025): आधुनिक कार्यप्रणाली और केस स्टडी।",
            "प्रौद्योगिकी एवं समाज मार्गदर्शिका (2026): भविष्य की संभावनाएं और सुझाव।",
        ],
    }


def generate_fallback_content(params: dict[str, Any]) -> dict[str, Any]:
    """Return high-quality structured fallback content tailored to user input."""
    if params["language"] == "Hindi":
        return _generate_hindi_fallback(params)
    return _generate_english_fallback(params)


def generate_structured_content(params: dict[str, Any]) -> dict[str, Any]:
    """
    Generate structured document content using Google Gemini API when available,
    falling back transparently to high-quality topic-aware sample content.
    """
    status = get_gemini_status()
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    model = status["model"]

    if not status["configured"]:
        return {
            "content": generate_fallback_content(params),
            "source": "fallback",
            "model_used": "smart-fallback-v1",
            "fallback_reason": "GEMINI_API_KEY is not configured in .env. Using Smart Fallback sample content.",
        }

    raw_fallbacks = os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-3.1-flash-lite,gemini-3.6-flash",
    )
    fallback_models = [m.strip() for m in raw_fallbacks.split(",") if m.strip()]
    candidates: list[str] = []
    for candidate in [model, *fallback_models]:
        if candidate not in candidates:
            candidates.append(candidate)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt = _build_prompt(params)
    except Exception as exc:
        reason = f"Gemini client initialization failed ({type(exc).__name__}: {str(exc)[:140]}). Using Smart Fallback content."
        return {
            "content": generate_fallback_content(params),
            "source": "fallback",
            "model_used": "smart-fallback-v1",
            "fallback_reason": reason,
        }

    errors: list[str] = []
    for candidate in candidates:
        try:
            response = client.models.generate_content(
                model=candidate,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.55,
                    max_output_tokens=4096,
                ),
            )
            raw_text = getattr(response, "text", None)
            if not raw_text:
                raise ValueError("Gemini API returned an empty response.")

            parsed = _extract_json_block(raw_text)
            normalized = _normalize_content(parsed, params)
            return {
                "content": normalized,
                "source": "gemini",
                "model_used": candidate,
                "fallback_reason": "",
            }
        except Exception as exc:
            err_msg = str(exc)
            errors.append(f"{candidate}: {type(exc).__name__} ({err_msg[:90]})")
            # Don't waste time retrying other models on authentication / permission failures
            upper_msg = err_msg.upper()
            if any(tok in upper_msg for tok in ("API_KEY_INVALID", "PERMISSION_DENIED", "401 ", "403 ")):
                break

    summary = "; ".join(errors[-2:]) if errors else "Unknown error"
    reason = f"Gemini API unavailable ({summary[:180]}). Using Smart Fallback content."
    return {
        "content": generate_fallback_content(params),
        "source": "fallback",
        "model_used": "smart-fallback-v1",
        "fallback_reason": reason,
    }
