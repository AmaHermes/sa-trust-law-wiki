#!/usr/bin/env python3
"""Extract clean statutory text from acts.co.za HTML.

The underlying Act (Trust Property Control Act 57 of 1988) is a work of the
South African legislature and is in the public domain. We strip all formatting,
ads, navigation, and the publisher's HTML and re-emit clean markdown.
"""
import re
import sys
from pathlib import Path
from html import unescape

RAW = Path(__file__).parent
OUT = RAW.parent / "act"
OUT.mkdir(parents=True, exist_ok=True)

# Section files keyed by their leading number/letter — we'll build ordering from this
SECTION_FILES = [
    ("act", "Preamble"),
    ("1_definitions", "1. Definitions"),
    ("2_certain_documents_deemed_to_be_trust_instruments", "2. Certain documents deemed to be trust instruments"),
    ("3_jurisdiction_of_masters", "3. Jurisdiction of Masters"),
    ("4_lodgement_of_trust_instrument", "4. Lodgement of trust instrument"),
    ("5_notification_of_address", "5. Notification of address"),
    ("6_authorization_of_trustee_and_security", "6. Authorization of trustee and security"),
    ("7_appointment_of_trustee_and_co_trustee_by_master", "7. Appointment of trustee and co-trustee by Master"),
    ("8_foreign_trustees", "8. Foreign trustees"),
    ("9_care_diligence_and_skill_required_of_trustee", "9. Care, diligence and skill required of trustee"),
    ("10_trust_account", "10. Trust account"),
    ("11_registration_and_identification_of_trust_property", "11. Registration and identification of trust property"),
    ("11a__beneficial_ownership", "11A. Beneficial ownership"),
    ("12_separate_position_of_trust_property", "12. Separate position of trust property"),
    ("13_power_of_court_to_vary_trust_provisions", "13. Power of court to vary trust provisions"),
    ("14_variation_of_trust_instrument", "14. Variation of trust instrument"),
    ("15_report_of_irregularities", "15. Report of irregularities"),
    ("16_master_may_call_upon_trustee_to_account", "16. Master may call upon trustee to account"),
    ("17_custody_of_documents", "17. Custody of documents"),
    ("18_copies_of_documents", "18. Copies of documents"),
    ("19_failure_by_trustee_to_account_or_perform_duties", "19. Failure by trustee to account or perform duties"),
    ("20_removal_of_trustee", "20. Removal of trustee"),
    ("21_resignation_by_trustee", "21. Resignation by trustee"),
]


def extract_body(html: str) -> str:
    """Pull the statutory text out of acts.co.za's wrapper.

    Strategy: find the ZOOMSTART/ZOOMSTOP comments (or fall back to known
    structure) and collect the text from all tables inside.
    """
    # Find content between ZOOMSTART and ZOOMSTOP
    m = re.search(r"<!--\s*ZOOMSTART\s*-->(.*?)<!--\s*ZOOMSTOP\s*-->", html, re.S)
    if m:
        body = m.group(1)
    else:
        # Fallback: take from the first content-bearing tag onward, stop at footer
        body = html

    # acts.co.za uses two-column tables: (subsection_label, text). Convert to plain.
    # First, normalize <a class="topiclink">term</a> → just the term text.
    body = re.sub(r'<a [^>]*class="topiclink"[^>]*>([^<]+)</a>', r"\1", body)
    # Strip all other links
    body = re.sub(r'<a [^>]*>([^<]+)</a>', r"\1", body)

    # Process tables: each row becomes "  LABEL  TEXT"
    out_lines = []
    # Find each table row
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) == 2:
            label = strip_html(cells[0]).strip()
            text = strip_html(cells[1]).strip()
            if label or text:
                # Indent based on label structure
                if re.match(r"^\([a-z]+\)$", label):
                    indent = "    "
                elif re.match(r"^\([ivx]+\)$", label):
                    indent = "        "
                elif re.match(r"^\([A-Z]+\)$", label):
                    indent = "            "
                else:
                    indent = ""
                if label:
                    out_lines.append(f"{indent}**{label}** {text}")
                else:
                    out_lines.append(f"{indent}{text}")
        elif len(cells) == 1:
            text = strip_html(cells[0]).strip()
            if text:
                out_lines.append(text)

    # Also catch paragraphs outside tables (e.g., section preamble — amendment notes)
    # Strip tables first, then pull <p> content
    no_tables = re.sub(r"<table.*?</table>", "", body, flags=re.S)
    preamble_lines = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", no_tables, re.S):
        text = strip_html(p).strip()
        if text and len(text) > 3 and not is_publisher_boilerplate(text):
            preamble_lines.append(text)
    # Prepend preamble (amendment history notes typically belong at top)
    out_lines = preamble_lines + out_lines

    # Drop any lingering publisher boilerplate from out_lines
    out_lines = [ln for ln in out_lines if not is_publisher_boilerplate(ln)]

    text = "\n\n".join(out_lines)
    # Collapse runs of blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s)
    s = unescape(s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


# Lines we never want — acts.co.za chrome that bleeds into the body
BOILERPLATE_PATTERNS = [
    re.compile(r"already a subscriber", re.I),
    re.compile(r"^tel:\s*0\d", re.I),
    re.compile(r"kyalami", re.I),
    re.compile(r"postal address", re.I),
    re.compile(r"^trust property control act,\s*1988\s*\(act no\.?\s*57\s*of\s*1988\)\s", re.I),
    re.compile(r"acts online", re.I),
    re.compile(r"^log in$", re.I),
]


def is_publisher_boilerplate(text: str) -> bool:
    for pat in BOILERPLATE_PATTERNS:
        if pat.search(text):
            return True
    return False


def main():
    for slug, title in SECTION_FILES:
        src = RAW / f"{slug}.html"
        if not src.exists():
            print(f"  ! missing: {slug}", file=sys.stderr)
            continue
        html = src.read_text(encoding="utf-8", errors="replace")
        body = extract_body(html)
        # Derive an output filename
        out_slug = slug.replace("__", "_")
        out_path = OUT / f"{out_slug}.md"
        # Frontmatter for Jekyll + just-the-docs
        fm = [
            "---",
            f'title: "{title}"',
            "layout: default",
            'parent: "The Act"',
            "---",
            "",
            f"# {title}",
            "",
            body,
            "",
            "---",
            "",
            "*Source: Trust Property Control Act 57 of 1988 — public domain (work of the South African legislature). Reformatted for clarity; the statutory text itself is unchanged.*",
        ]
        out_path.write_text("\n".join(fm), encoding="utf-8")
        print(f"  ✓ {out_path.name}  ({len(body)} chars)")


if __name__ == "__main__":
    main()
