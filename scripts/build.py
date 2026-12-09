"""Build public/index.html from src/template.html and the LinkedIn text in life-tracker."""

import base64
import hashlib
import html
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
TEMPLATE = SRC / "template.html"
OUTPUT = ROOT / "public/index.html"
HEADERS = ROOT / "public/_headers"
PREVIEW_IMAGE = ROOT / "public/og.png"
SOURCE_REPO = "kazuho-shibuya/life-tracker"
SOURCE_PATH = "projects/career/artefacts/linkedin.md"
LONDON_COMPANIES = {"Ophelos"}

ROLE_HEADING = re.compile(
    r"^### ([^\n]+?), ([^\n]+) \(([^\n]+)\)\n(.*?)(?=^### |\Z)",
    re.MULTILINE | re.DOTALL,
)


class BuildError(Exception):
    """The source text or the template is not in the shape the build expects."""


def section(md, heading):
    match = re.search(
        rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)",
        md,
        flags=re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise BuildError(f"linkedin.md has no '## {heading}' section")
    return match.group(1)


def first_block(text, where):
    match = re.search(r"```\n(.*?)\n```", text, flags=re.DOTALL)
    if not match:
        raise BuildError(f"{where} has no fenced block")
    if not match.group(1).strip():
        raise BuildError(f"{where} has an empty fenced block")
    return match.group(1)


def paragraphs(block):
    return [p.strip() for p in block.split("\n\n") if p.strip()]


SELECTED_HEADING = "8. Selected work on kazuhoshibuya.com"
SELECTED_LINE = re.compile(r"^- (.+?): (.+?), (.+?), bullet (\d+)$")


def selected_work(text, roles):
    """The site's Selected work: each line names a heading, a role and that role's bullet number."""
    picks = []
    for line in text.splitlines():
        if not line.startswith("- "):
            continue
        match = SELECTED_LINE.match(line)
        if not match:
            raise BuildError(f"a selected-work line must read '- Heading: Title, Company, bullet N': {line!r}")
        heading, title, company, number = match.groups()
        role = next((r for r in roles if r["title"] == title and r["company"] == company), None)
        if role is None:
            raise BuildError(f"selected work names a role that is not in Experience: {title}, {company}")
        if not 1 <= int(number) <= len(role["bullets"]):
            raise BuildError(f"{title}, {company} has {len(role['bullets'])} bullets, not {number}")
        picks.append((heading, role["bullets"][int(number) - 1]))
    if not picks:
        raise BuildError(f"'## {SELECTED_HEADING}' lists no bullets")
    return picks


def parse(md, london_companies=LONDON_COMPANIES):
    headline = first_block(section(md, "1. Headline"), "the headline").strip()
    parts = [p.strip() for p in headline.split("|")]
    if len(parts) != 5:
        raise BuildError(f"the headline needs 5 parts separated by '|', found {len(parts)}")
    role, skills, focus, years, city = parts

    about = paragraphs(first_block(section(md, "2. About"), "About"))
    stack_lines = about[-1].splitlines()
    unlabelled = [line for line in stack_lines if ": " not in line]
    if unlabelled:
        raise BuildError(f"stack lines need 'Label: value': {unlabelled}")
    stack = [tuple(line.split(": ", 1)) for line in stack_lines]

    experience = section(md, "5. Experience")
    found = ROLE_HEADING.findall(experience)
    headings = re.findall(r"^### ", experience, flags=re.MULTILINE)
    if not found or len(found) != len(headings):
        raise BuildError(f"role headings must read '### Title, Company (dates)'; matched {len(found)} of {len(headings)}")

    roles = []
    for title, company, dates, body in found:
        lines = first_block(body, f"role '{title}, {company}'").splitlines()
        bullets = [line[1:].strip() for line in lines if line.startswith("•")]
        if not bullets:
            raise BuildError(f"role '{title}, {company}' has no '•' bullets")
        roles.append(
            {
                "title": title,
                "company": company,
                "dates": dates,
                "city": "ldn" if company in london_companies else "tyo",
                "summary": lines[0].strip(),
                "bullets": bullets,
            }
        )

    return {
        "headline": headline,
        "role": role,
        "skills": skills,
        "focus": [f.strip() for f in focus.split("·")],
        "years": years,
        "city": city,
        "about": about[:-1],
        "stack": stack,
        "roles": roles,
        "selected": selected_work(section(md, SELECTED_HEADING), roles),
    }


def focus_html(focus):
    items = [html.escape(f) for f in focus]
    spans = [f"<span>{item}<em>·</em></span>" for item in items[:-1]] + [f"<span>{items[-1]}</span>"]
    return "".join(spans)


def about_html(about):
    out = [f'      <p class="lead">{html.escape(about[0])}</p>']
    out += [f"      <p>{html.escape(p)}</p>" for p in about[1:]]
    return "\n".join(out)


def experience_html(roles):
    out = ['<ol class="roles">']
    current_city = None
    for r in roles:
        if r["city"] != current_city:
            zone = f'<li class="zone {r["city"]}">{"London" if r["city"] == "ldn" else "Tokyo"}</li>'
            if current_city is None:
                out[-1] += zone
            else:
                out.append(f"      {zone}")
            current_city = r["city"]
        items = "\n".join(f"              <li>{html.escape(b)}</li>" for b in r["bullets"])
        dates = html.escape(r["dates"])
        title = html.escape(r["title"])
        company = html.escape(r["company"])
        summary = html.escape(r["summary"])
        out.append(
            f'      <li class="role {r["city"]}">\n'
            f'        <p class="when">{dates}</p>\n'
            f"        <div>\n"
            f"          <h3>{title} <span>{company}</span></h3>\n"
            f'          <p class="summary">{summary}</p>\n'
            f"          <details>\n"
            f"            <summary>Highlights</summary>\n"
            f"            <ul>\n{items}\n            </ul>\n"
            f"          </details>\n"
            f"        </div>\n"
            f"      </li>"
        )
    out.append("    </ol>")
    return "\n".join(out)


def stack_html(stack):
    rows = []
    for label, value in stack:
        term = html.escape(label)
        description = html.escape(value)
        rows.append(f"      <div><dt>{term}</dt><dd>{description}</dd></div>")
    return "\n".join(rows)


def selected_html(selected):
    return "\n".join(
        f"      <li>\n        <h3>{html.escape(heading)}</h3>\n        <p>{html.escape(text)}</p>\n      </li>"
        for heading, text in selected
    )


def include_files(template, folder=SRC):
    def contents(match):
        path = folder / match.group(1)
        if not path.exists():
            raise BuildError(f"the template includes {match.group(1)}, which is not in {folder.name}/")
        contents = path.read_text().rstrip("\n")
        if "{{" in contents:
            raise BuildError(f"{match.group(1)} contains a placeholder; only the template may have them")
        return contents

    return re.sub(r"\{\{include: (.+?)\}\}", contents, template)


def render(template, data):
    page = template.replace("{{headline}}", html.escape(data["headline"]))
    page = page.replace("{{role}}", html.escape(data["role"]))
    page = page.replace("{{city}}", html.escape(data["city"]))
    page = page.replace("{{focus}}", focus_html(data["focus"]))
    page = page.replace("{{skills}}", html.escape(data["skills"]))
    page = page.replace("{{years}}", html.escape(data["years"]))
    page = page.replace("{{about}}", about_html(data["about"]))
    page = page.replace("{{experience}}", experience_html(data["roles"]))
    page = page.replace("{{stack}}", stack_html(data["stack"]))
    page = page.replace("{{selected-work}}", selected_html(data["selected"]))
    leftover = re.findall(r"\{\{.*?\}\}", page)
    if leftover:
        raise BuildError(f"unfilled placeholders: {leftover}")
    return page


def image_version(path):
    """The first 8 hex characters of the file's sha256, so a changed image gets a new address."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def csp_hash(code):
    return "'sha256-" + base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() + "'"


def headers_file(page):
    """Cloudflare's _headers file: a strict policy that allows only this page's own inline code."""
    # A src script is not inline, and structured data never runs, so neither needs a hash.
    with_attributes = re.findall(
        r'<style\s[^>]*>|<script\s(?!type="application/ld\+json">)(?!(?:[^>]*\s)?src=)[^>]*>', page, flags=re.IGNORECASE
    )
    if with_attributes:
        raise BuildError(f"inline script and style tags must have no attributes, or the policy gets no hash for them: {with_attributes}")
    scripts = [csp_hash(code) for code in re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL | re.IGNORECASE)]
    styles = [csp_hash(code) for code in re.findall(r"<style>(.*?)</style>", page, flags=re.DOTALL | re.IGNORECASE)]
    policy = "; ".join(
        [
            "default-src 'none'",
            "script-src " + " ".join(scripts + ["https://static.cloudflareinsights.com"]),
            "style-src " + " ".join(styles),
            "font-src 'self'",
            "img-src 'self' data:",
            "connect-src 'self' https://cloudflareinsights.com",
            "base-uri 'none'",
            "form-action 'none'",
            "frame-ancestors 'none'",
        ]
    )
    rules = [
        ("Content-Security-Policy", policy),
        ("Strict-Transport-Security", "max-age=31536000; includeSubDomains"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
        ("Cross-Origin-Opener-Policy", "same-origin"),
    ]
    return "/*\n" + "".join(f"  {name}: {value}\n" for name, value in rules)


def read_source():
    """The LinkedIn text on life-tracker's main branch, so a local checkout that is behind cannot build an old page."""
    result = subprocess.run(
        ["gh", "api", "-H", "Accept: application/vnd.github.raw", f"repos/{SOURCE_REPO}/contents/{SOURCE_PATH}?ref=main"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise BuildError(f"could not read {SOURCE_PATH} from {SOURCE_REPO} main: {result.stderr.strip()[:200]}")
    return result.stdout


def main():
    if os.environ.get("CI"):
        print("skipped: linkedin.md is private and not available in CI; checking the committed page")
        return 0
    try:
        data = parse(read_source())
        template = include_files(TEMPLATE.read_text())
        template = template.replace("{{og_version}}", image_version(PREVIEW_IMAGE))
        page = render(template, data)
        headers = headers_file(page)
        OUTPUT.write_text(page)
        HEADERS.write_text(headers)
    except BuildError as error:
        print(f"build failed: {error}", file=sys.stderr)
        return 1
    print(f"built {OUTPUT.relative_to(ROOT)} from linkedin.md: {len(data['roles'])} roles, {len(data['about'])} about paragraphs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
