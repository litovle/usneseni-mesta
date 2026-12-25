from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .format import budget_change_count_label, format_date, format_full_date
from .inline_refs import render_inline_refs
from .paths import meeting_from_id, resolution_url, ro_url, rz_anchor, slug_from_id
from tools.resolution_ids import require_resolution_id
from .ro_summary import summarize_opatreni_plain
from .relationships import RESOLUTION_ID, render_decision_history, render_later_revocations
from .topics import topic_category, topic_label
from .text_blocks import render_text_blocks


def organ_label(code: str) -> str:
    return {
        "RM": "Rada města",
        "ZM": "Zastupitelstvo",
    }.get(code, code)


def meeting_word(code: str) -> str:
    """The council holds a "zasedání", the town board a "schůze"."""
    return "zasedání" if code == "ZM" else "schůze"


def resolution_count_label(count: int) -> str:
    if count == 1:
        return "1 usnesení"
    if 2 <= count <= 4:
        return f"{count} usnesení"
    return f"{count} usnesení"


def truncate_preview(text: str, limit: int = 180) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    prefix = text[:limit]
    boundary = prefix.rfind(" ")
    return (prefix[:boundary] if boundary > limit / 2 else prefix).rstrip() + "…"


def resolution_seo(resolution: Dict) -> Dict[str, str]:
    """Use excerpts of this resolution only, never related decisions or model labels."""
    subject = re.sub(r"\s+", " ", resolution.get("subject") or "").strip()
    items = [re.sub(r"\s+", " ", item.get("text") or "").strip()
             for item in resolution.get("items") or []]
    actions = resolution.get("actions") or []
    if subject and len(actions) == 1:
        subject = f"{actions[0]} {subject}"
    paragraphs = [text for text in [subject, *items, resolution.get("tail") or ""] if text.strip()]
    agenda_title = (resolution.get("agenda_title") or "").strip()
    excerpt = truncate_preview(agenda_title or (paragraphs[0] if paragraphs else "Usnesení"), 55)
    title = f"{excerpt} | {resolution['id']} | Litovel"
    prefix = f"{resolution.get('organ') or 'Město Litovel'}, {format_full_date(resolution.get('datum') or '')}. "
    text = " ".join(paragraphs) or f"Usnesení {resolution['id']}."
    return {"seo_title": title, "description": truncate_preview(prefix + text, 159)}


def render_resolution_preview(resolution: Dict) -> str:
    """Render the agenda title, subject and first three labelled items as browser search."""
    items = resolution.get("items") or []
    actions = resolution.get("actions") or []
    summary = f"{len(items)} rozhodnutí" if len(items) > 1 else ", ".join(actions)
    parts = [f'<div class="usn-summary">{html.escape(summary)}</div>'] if summary else []
    agenda_title = (resolution.get("agenda_title") or "").strip()
    if agenda_title:
        parts.insert(0, f'<div class="usn-agenda-title"><strong>{html.escape(agenda_title)}</strong></div>')
    subject = truncate_preview(resolution.get("subject") or "")
    if subject:
        if items and len(actions) == 1:
            subject = f"{actions[0]} {subject}"
        parts.append(f'<div class="usn-snippet">{html.escape(subject)}</div>')
    if items:
        previews = []
        for item in items[:3]:
            label = str(item.get("label") or "")
            label_html = f'<strong class="usn-action-label">{html.escape(label)})</strong> ' if label else ""
            text = html.escape(truncate_preview(item.get("text") or ""))
            previews.append(f"<li>{label_html}{text}</li>")
        parts.append('<ul class="usn-action-preview">' + "".join(previews) + "</ul>")
        remaining = len(items) - 3
        if remaining > 0:
            prefix = "Další" if remaining < 5 else "Dalších"
            parts.append(f'<div class="usn-actions-more">{prefix} {remaining} rozhodnutí</div>')
    elif not subject and resolution.get("tail"):
        parts.append(f'<div class="usn-snippet">{html.escape(truncate_preview(resolution["tail"]))}</div>')
    return "\n".join(parts)


def render_back_link(
    default_href: str = "/usneseni/",
    default_label: str = "← Zpět na vyhledávání",
    allowed_prefixes: Optional[Tuple[str, ...]] = None,
    wrapper_class: Optional[str] = None,
) -> str:
    prefixes = allowed_prefixes or ("/usneseni",)
    prefixes_value = html.escape(" ".join(prefixes), quote=True)
    prefixes_attr = f' data-back-prefixes="{prefixes_value}"' if prefixes != ("/usneseni",) else ""
    wrapper_attr = f' class="{wrapper_class}"' if wrapper_class else ""
    return f"""
<p{wrapper_attr}>
  <a href="{default_href}" id="back-link">{default_label}</a>
</p>

<script src="/usneseni/back-link.js" defer{prefixes_attr}></script>
"""


def render_meeting_link(resolution: Dict) -> str:
    rid = resolution["id"]
    org, meeting, year = meeting_from_id(rid)
    url = f"/usneseni/{year}/{org}-{meeting}/"
    source = "z tohoto zasedání" if org == "ZM" else "z této schůze"
    return f"""
<p>
  <a href="{url}">
    → Všechna usnesení {source}
  </a>
</p>
"""


def render_resolution_content(resolution: Dict, resolutions_by_id: Optional[Dict[str, Dict]] = None) -> str:
    parts: List[str] = [render_back_link(), render_meeting_link(resolution)]
    agenda_title = (resolution.get("agenda_title") or "").strip()
    if agenda_title:
        parts.append(f'<h2 id="bod-programu">{html.escape(agenda_title)}</h2>')
    actions = resolution.get("actions", [])
    subject = resolution.get("subject")
    items = resolution.get("items", [])

    def render_text(text):
        return render_text_blocks(text, lambda part: render_inline_refs(part, resolution, resolutions_by_id))

    if subject:
        action = f"{html.escape(actions[0])} " if len(actions) == 1 else ""
        parts.append(f'<p id="predmet">{action}{render_text(subject)}</p>')

    for index, item in enumerate(items, start=1):
        label = html.escape(item.get("label", ""))
        text = render_text(item.get("text", ""))
        parts.append(f'<p id="bod-{index}"><strong>{label})</strong> {text}</p>')

    if resolution.get("tail"):
        parts.append(f'<p id="dovetek">{render_text(resolution["tail"])}</p>')

    return "\n".join(parts)


def render_references_section(title: str, ids: List[str]) -> str:
    if not ids:
        return ""

    lines = [f"<h2>{title}</h2>", "<ul>"]
    for rid in sorted(set(ids)):
        lines.append(f'<li><a href="{resolution_url(rid)}">{html.escape(rid)}</a></li>')
    lines.append("</ul>")
    return "\n".join(lines)


def budget_change_sort_key(value: str):
    match = re.match(r"^(\d+)/(\d{4})/(RM|ZM)$", value)
    if not match:
        return (9999, value)
    number, year, organ = match.groups()
    return (int(year), organ, int(number))


def render_budget_links_section(resolution: Dict) -> str:
    approved = resolution.get("budget_opatreni_approved") or []
    budget_links = resolution.get("budget_change_links") or []
    if not approved and not budget_links:
        return ""

    lines = ['<section class="usn-budget-links">', "<h2>Rozpočtová opatření</h2>"]

    seen_approved = set()
    approved_lines = []
    for link in approved:
        opatreni_id = link.get("opatreni_id")
        if not opatreni_id or opatreni_id in seen_approved:
            continue
        seen_approved.add(opatreni_id)
        approved_lines.append(f'<li><a href="{ro_url(opatreni_id)}">{html.escape(opatreni_id)}</a></li>')

    seen_budget_changes = set()
    budget_change_lines = []
    for link in sorted(budget_links, key=lambda item: budget_change_sort_key(item.get("budget_change_id", ""))):
        budget_change_id = link.get("budget_change_id")
        opatreni_id = link.get("opatreni_id")
        if not budget_change_id or not opatreni_id:
            continue

        key = (budget_change_id, opatreni_id)
        if key in seen_budget_changes:
            continue
        seen_budget_changes.add(key)

        url = ro_url(opatreni_id) + "#" + rz_anchor(budget_change_id)
        plain_title = (link.get("plain_title") or "").strip()
        affected_place = (link.get("affected_place") or "").strip()
        label = f"Rozpočtová změna {html.escape(budget_change_id)}"
        if plain_title:
            label += f": {html.escape(plain_title)}"
        if affected_place and affected_place.lower() not in plain_title.lower():
            label += f" ({html.escape(affected_place)})"
        budget_change_lines.append("<li>" f'<a href="{url}">{label}</a> ' f"v {html.escape(opatreni_id)}" "</li>")

    if approved_lines:
        lines.append("<h3>Odkazováno z rozpočtového opatření</h3>")
        lines.append("<ul>")
        lines.extend(approved_lines)
        lines.append("</ul>")

    if budget_change_lines:
        lines.append("<h3>Zmiňuje rozpočtové změny</h3>")
        lines.append(
            f'<details class="usn-budget-change-list" open>'
            f'<summary>{budget_change_count_label(len(budget_change_lines))}</summary>'
            "<ul>"
        )
        lines.extend(budget_change_lines)
        lines.append("</ul></details>")

    lines.append("</section>")
    return "\n".join(lines)


def build_meeting_navigation(resolutions: List[Dict]) -> Dict[str, Dict]:
    """Order available resolutions numerically within their organ, meeting and year."""
    groups = {}
    for resolution in resolutions:
        rid = resolution.get("id")
        date = resolution.get("datum")
        if not isinstance(rid, str) or not RESOLUTION_ID.fullmatch(rid):
            continue
        parts = require_resolution_id(rid)
        if not isinstance(date, str) or date[:4] != str(parts.year) or "organ" not in resolution:
            continue
        groups.setdefault((parts.organ, parts.meeting, parts.year), set()).add(rid)

    navigation = {}
    for group in groups.values():
        ordered = sorted(group, key=lambda rid: (require_resolution_id(rid).number, rid))
        for index, rid in enumerate(ordered):
            neighbors = {}
            if index > 0:
                previous = ordered[index - 1]
                neighbors["previous"] = {"id": previous, "url": resolution_url(previous)}
            if index + 1 < len(ordered):
                following = ordered[index + 1]
                neighbors["next"] = {"id": following, "url": resolution_url(following)}
            navigation[rid] = neighbors
    return navigation


def write_resolution(
    resolution: Dict,
    output_root: Path,
    refs_out_map: Dict[str, List[str]],
    refs_in_map: Dict[str, List[str]],
    resolutions_by_id: Optional[Dict[str, Dict]] = None,
    meeting_navigation: Optional[Dict] = None,
) -> Tuple[str, str, str, str]:
    rid = resolution["id"]
    slug = slug_from_id(rid)
    year = resolution["datum"][:4]
    target_dir = output_root / "usneseni" / year / slug
    target_dir.mkdir(parents=True, exist_ok=True)
    permalink = f"/usneseni/{year}/{slug}/"

    seo = resolution_seo(resolution)
    frontmatter = (
        "---\n"
        "layout: usneseni\n"
        f'title: "Usnesení {rid}"\n'
        f"seo_title: {json.dumps(seo['seo_title'], ensure_ascii=False)}\n"
        f"description: {json.dumps(seo['description'], ensure_ascii=False)}\n"
        f'cislo: "{rid}"\n'
        f'organ: "{resolution.get("organ", "")}"\n'
        f'datum: "{resolution.get("datum", "")}"\n'
    )
    category = topic_category(resolution)
    if category:
        frontmatter += f"classification_category: {json.dumps(category, ensure_ascii=False)}\n"
        frontmatter += f"classification_label: {json.dumps(topic_label(category), ensure_ascii=False)}\n"
    if resolution.get("term_id"):
        frontmatter += f'term_id: "{resolution.get("term_id")}"\n'
    if resolution.get("term_label"):
        frontmatter += f'term_label: "{resolution.get("term_label")}"\n'
    if meeting_navigation:
        frontmatter += f"meeting_navigation: {json.dumps(meeting_navigation, ensure_ascii=False)}\n"
    frontmatter += (
        f"permalink: {permalink}\n"
        "---\n\n"
    )

    content = render_resolution_content(resolution, resolutions_by_id)
    if resolutions_by_id is not None:
        notice = render_later_revocations(resolution, refs_in_map.get(rid, []), resolutions_by_id, truncate_preview)
        if notice:
            content = notice + "\n" + content
    budget_links_section = render_budget_links_section(resolution)
    if budget_links_section:
        content += "\n" + budget_links_section
    if resolutions_by_id is None:
        content += render_references_section("Odkazuje na", refs_out_map.get(rid, []))
        content += render_references_section("Je odkazováno z", refs_in_map.get(rid, []))
    else:
        history = render_decision_history(resolution, refs_out_map.get(rid, []), refs_in_map.get(rid, []),
                                          resolutions_by_id, render_resolution_preview)
        if history:
            content += "\n" + history

    (target_dir / "index.html").write_text(frontmatter + content, encoding="utf-8")
    return year, rid, permalink, resolution.get("datum", "")


def write_year_index(
    year: str,
    entries: List[Tuple[str, str, str]],
    meetings: List[Tuple[str, str, str]],
    output_root: Path,
    opatreni_entries: Optional[List[Dict]] = None,
    resolutions_by_id: Optional[Dict[str, Dict]] = None,
) -> None:
    target_dir = output_root / "usneseni" / year
    target_dir.mkdir(parents=True, exist_ok=True)

    rm = []
    zm = []
    for slug, url, date in meetings:
        if slug.startswith("RM-"):
            rm.append((slug, url, date))
        elif slug.startswith("ZM-"):
            zm.append((slug, url, date))

    def sort_meetings(items):
        return sorted(items, key=lambda item: int(item[0].split("-")[1]))

    def sort_resolutions(items):
        def key(item):
            rid, _, date = item
            parts = require_resolution_id(rid)
            return (
                date or "",
                parts.year,
                parts.meeting,
                parts.organ,
                parts.number,
            )

        return sorted(items, key=key, reverse=True)

    lines = [
        "---",
        "layout: usneseni_year",
        f"title: Usnesení {year}",
        f"seo_title: Usnesení rady a zastupitelstva Litovel {year}",
        f"description: Přehled usnesení rady a zastupitelstva města Litovel za rok {year}. Jednotlivé schůze a zasedání, data jednání a odkazy na úplné znění usnesení.",
        f"permalink: /usneseni/{year}/",
        "---",
        "",
        f"<h1>Usnesení {year}</h1>",
    ]

    sorted_entries = sort_resolutions(entries)
    grouped_entries: Dict[Tuple[str, str], List[Tuple[str, str, str]]] = {}
    for entry in sorted_entries:
        rid, _, date = entry
        org, meeting, _ = meeting_from_id(rid)
        grouped_entries.setdefault((org, meeting), []).append(entry)

    lines += ["", "<h2>Schůze a zasedání</h2>", '<div class="usn-year-groups">']
    for (org, meeting), meeting_entries in grouped_entries.items():
        meeting_date = meeting_entries[0][2]
        meeting_url = f"/usneseni/{year}/{org}-{meeting}/"
        lines += [
            '<details class="usn-year-group">',
            "<summary>",
            f'<span class="usn-year-group-title">{html.escape(organ_label(org))} · {meeting_word(org)} {html.escape(meeting)}</span>',
            f'<span class="usn-date">{html.escape(format_date(meeting_date))}</span>',
            f'<span class="usn-year-group-count">{resolution_count_label(len(meeting_entries))}</span>',
            "</summary>",
            f'<p class="usn-more"><a href="{meeting_url}">Otevřít stránku {meeting_word(org)}</a></p>',
            "<ul>",
        ]
        for rid, permalink, _ in meeting_entries:
            resolution = (resolutions_by_id or {}).get(rid, {})
            agenda_title = (resolution.get("agenda_title") or "").strip()
            label = f"{rid} — {agenda_title}" if agenda_title else rid
            lines.append(f'<li><a href="{permalink}">{html.escape(label)}</a></li>')
        lines += ["</ul>", "</details>"]
    lines.append("</div>")

    if opatreni_entries:
        lines += ["", "<h2>Rozpočtová opatření</h2>", '<div class="usn-year-ro-list">']
        for opatreni in sorted(
            opatreni_entries,
            key=lambda item: (item.get("approval_date") or "", item.get("year", 0), item.get("number", 0)),
            reverse=True,
        ):
            oid = opatreni["id"]
            approval_date = opatreni.get("approval_date") or ""
            plain_summary = summarize_opatreni_plain(opatreni)
            link = (
                f'<a href="{ro_url(oid)}">{html.escape(oid.replace("/", "-"))} '
                f'<span class="usn-date">{html.escape(format_date(approval_date))}</span></a>'
            )
            if plain_summary:
                lines.append(f'<div class="usn-year-ro-card">{link}<div class="usn-summary">{html.escape(plain_summary)}</div></div>')
            else:
                lines.append(f'<div class="usn-year-ro-card">{link}</div>')
        lines += [
            "</div>",
            '<p class="usn-more"><a href="/rozpoctova-opatreni/">Všechna rozpočtová opatření</a></p>',
        ]

    (target_dir / "index.html").write_text("\n".join(lines), encoding="utf-8")


def write_meeting_index(
    year: str,
    org: str,
    meeting: str,
    entries: List[Tuple[str, str, Optional[str], List[str]]],
    meta: Dict,
    output_root: Path,
    resolutions_by_id: Optional[Dict[str, Dict]] = None,
) -> None:
    slug = f"{org}-{meeting}"
    target_dir = output_root / "usneseni" / year / slug
    target_dir.mkdir(parents=True, exist_ok=True)

    organ = meta.get("organ", "")
    datum = meta.get("datum") or ""
    term_label = meta.get("term_label") or ""
    meta_parts = [datum]
    if term_label:
        meta_parts.append(term_label)
    meta_parts.append(f"{len(entries)} usnesení")

    lines = [
        "---",
        "layout: usneseni_meeting",
        f"title: {organ} – {meeting_word(org)} {meeting} ({year})",
        "description: " + json.dumps(
            f"{organ}, {meeting}. {meeting_word(org)} dne {format_full_date(datum)}. "
            f"Přehled {len(entries)} usnesení s odkazy na jejich úplné znění.", ensure_ascii=False),
        *([f'term_id: "{meta.get("term_id")}"'] if meta.get("term_id") else []),
        *([f'term_label: "{term_label}"'] if term_label else []),
        f"meeting_organ: {org}",
        f"meeting_number: {int(meeting)}",
        f'meeting_date: "{datum}"',
        f"resolution_count: {len(entries)}",
        f"permalink: /usneseni/{year}/{slug}/",
        "---",
        "",
        f"<h1>{organ}: {meeting}. {meeting_word(org)}</h1>",
        f'<p class="usn-meta">{html.escape(" • ".join(meta_parts))}</p>',
        "",
        '<ul class="usn-results">',
    ]

    for rid, permalink, subject, actions in sorted(entries):
        resolution = (resolutions_by_id or {}).get(rid, {"subject": subject, "actions": actions})
        preview = render_resolution_preview(resolution)

        lines.append(f"""
<li class="usn-result">
  <a href="{permalink}" class="usn-card">
    <div class="usn-head">
      <strong>{html.escape(rid)}</strong>
      <span class="usn-date">{html.escape(datum)}</span>
    </div>

    {preview}
  </a>
</li>
""")

    lines.append("</ul>")
    (target_dir / "index.html").write_text("\n".join(lines), encoding="utf-8")
