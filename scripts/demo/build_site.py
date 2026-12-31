"""Build the static showcase in site/ from the texts below and a report exported by RepoGuardian.

Usage: python scripts/demo/build_site.py <report.json>
Everything that comes from the report is escaped. Standard library only.
"""

import html
import json
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
REPO = "https://github.com/xhamadi/repoguardian-ai"
ACCESS = "https://xhamadi.github.io/accessagent/"
NAV = [("index.html", "Overview"), ("example.html", "Example report"), ("screenshots.html", "Screenshots"), ("security.html", "Security")]
esc = html.escape


def page(name: str, title: str, description: str, body: str) -> None:
    items = "\n".join(
        f'          <li><a href="{href}"{" aria-current=" + chr(34) + "page" + chr(34) if href == name else ""}>{label}</a></li>'
        for href, label in NAV
    )
    text = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{description}">
  <link rel="stylesheet" href="assets/style.css">
</head>
<body>
  <a class="skip-link" href="#main">Skip to main content</a>
  <header class="site-header">
    <div class="wrap">
      <a class="brand" href="index.html">RepoGuardian AI</a>
      <nav class="site-nav" aria-label="Main">
        <ul>
{items}
          <li><a href="{REPO}">Source code on GitHub</a></li>
        </ul>
      </nav>
    </div>
  </header>

  <main id="main" class="wrap">
{body.strip()}
  </main>

  <footer class="site-footer">
    <div class="wrap">
      <p>RepoGuardian AI is open source under the MIT License, by Hammad Hassan.
        <a href="{REPO}">Source code on GitHub</a>.</p>
      <p>Related project: <a href="{ACCESS}">AccessAgent</a>, an AI accessibility auditor. It checked these
        four pages on 23 December 2026 and found no issues. The check used automatic rules and the keyboard, without its AI part.
        Automatic checks find only some problems.</p>
    </div>
  </footer>
</body>
</html>
"""
    (SITE / name).write_text(text, encoding="utf-8", newline="\n")


INDEX = f"""
    <h1>RepoGuardian AI: review Python code you do not trust</h1>
    <p class="lead">
      RepoGuardian AI scans a Python repository on your own computer <strong>without ever running its code</strong>, lets you
      decide on every finding, and can ask a <strong>local</strong> AI model for explanations.
    </p>
    <div class="actions">
      <a class="button" href="{REPO}#run-it-locally">How to run it locally</a>
      <a class="button secondary" href="example.html">See an example report</a>
    </div>
    <p class="muted">This page is a static showcase. The tool itself runs on your own computer.</p>

    <h2>The problem</h2>
    <p>You found a useful Python project, or somebody sent you one. What is in it? Three things make that hard to answer:</p>
    <ul>
      <li><strong>The repository can work against you.</strong> Many tools obey settings inside the project they check. A folder
        name or a <code># nosec</code> comment is enough to hide code from them.</li>
      <li><strong>Scanner output is a flat list.</strong> Real bugs, style remarks and false alarms look the same.</li>
      <li><strong>AI assistants usually run in the cloud.</strong> For private code, sending it away is often not allowed.</li>
    </ul>

    <h2>What it does</h2>
    <ol>
      <li><strong>Imports</strong> a ZIP file or a public GitHub repository. Hostile archives are refused.</li>
      <li><strong>Scans</strong> with Ruff, Bandit and three built-in structure checks. The repository's own settings cannot hide
        an imported file.</li>
      <li><strong>Shows</strong> each finding with its code, so that you can decide: confirmed, false positive, accepted risk or
        fixed.</li>
      <li><strong>Explains</strong> a finding with a local Ollama model, if you want. Every answer is marked as unverified.</li>
      <li><strong>Proposes fixes</strong> as a diff. You approve or reject, and export a patch. Your files are never changed.</li>
    </ol>

    <h2>Demo</h2>
    <figure>
      <video controls preload="metadata" width="1280" height="720" aria-describedby="demo-description">
        <source src="media/demo.mp4" type="video/mp4">
        Your browser cannot play this video. <a href="media/demo.mp4">Download the demo video (MP4)</a>.
      </video>
      <figcaption>A real review of the public repository Bottle on a laptop, with the local model llama3. The wait for the model is
        shown much faster than it was. The video has no sound.</figcaption>
    </figure>
    <details>
      <summary>Text description of the demo video</summary>
      <div id="demo-description">
        <ol>
          <li>The address of a GitHub repository is typed in, and the repository is imported.</li>
          <li>A scan is started. A table shows for each tool how many files it read and what it found.</li>
          <li>A finding about <code>eval</code> is opened, with its code. The local model is asked to explain it, and the answer
            appears with the note that it is unverified.</li>
          <li>Another finding is fixed without the model, by editing the code. The change is shown as a diff with six structural checks and is approved.</li>
          <li>Finally the report is opened.</li>
        </ol>
      </div>
    </details>

    <h2 id="architecture">How it works</h2>
    <figure class="diagram">
      <div class="diagram-scroll" tabindex="0" role="region" aria-label="Diagram (scrolls sideways on small screens)">
      <svg viewBox="0 0 980 250" role="img" aria-labelledby="arch-title arch-desc" xmlns="http://www.w3.org/2000/svg">
        <title id="arch-title">How RepoGuardian AI works</title>
        <desc id="arch-desc">A ZIP file or a public GitHub repository is imported; every entry is checked. Ruff, Bandit and the
          structure checks scan the files in separate processes. Findings are stored in SQLite and reviewed in the browser, where
          a person decides and exports a patch or a report. On request, a redacted excerpt goes to an Ollama model on the same
          computer.</desc>
        <defs>
          <marker id="arrowhead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path class="arrow" d="M0,0 L10,5 L0,10 z"/>
          </marker>
        </defs>
        <rect class="box" x="10" y="80" width="140" height="64" rx="8"/>
        <text x="80" y="107" text-anchor="middle">ZIP or GitHub</text>
        <text class="small" x="80" y="127" text-anchor="middle">not trusted</text>
        <rect class="box" x="190" y="80" width="140" height="64" rx="8"/>
        <text x="260" y="107" text-anchor="middle">Import</text>
        <text class="small" x="260" y="127" text-anchor="middle">checks every entry</text>
        <rect class="box" x="370" y="55" width="170" height="114" rx="8"/>
        <text x="455" y="80" text-anchor="middle">Scan</text>
        <text class="small" x="455" y="103" text-anchor="middle">Ruff</text>
        <text class="small" x="455" y="123" text-anchor="middle">Bandit</text>
        <text class="small" x="455" y="143" text-anchor="middle">structure checks</text>
        <text class="small" x="455" y="161" text-anchor="middle">separate processes</text>
        <rect class="box" x="580" y="80" width="170" height="64" rx="8"/>
        <text x="665" y="107" text-anchor="middle">Review in browser</text>
        <text class="small" x="665" y="127" text-anchor="middle">127.0.0.1 only</text>
        <rect class="box" x="790" y="80" width="180" height="64" rx="8"/>
        <text x="880" y="107" text-anchor="middle">Your decision</text>
        <text class="small" x="880" y="127" text-anchor="middle">patch or report</text>
        <rect class="box llm" x="540" y="198" width="250" height="44" rx="8"/>
        <text x="665" y="225" text-anchor="middle">Ollama, on this computer</text>
        <path class="edge" d="M150 112 H188" marker-end="url(#arrowhead)"/>
        <path class="edge" d="M330 112 H368" marker-end="url(#arrowhead)"/>
        <path class="edge" d="M540 112 H578" marker-end="url(#arrowhead)"/>
        <path class="edge" d="M750 112 H788" marker-end="url(#arrowhead)"/>
        <path class="edge dashed" d="M650 144 V196" marker-end="url(#arrowhead)"/>
        <path class="edge dashed" d="M682 198 V146" marker-end="url(#arrowhead)"/>
      </svg>
      </div>
      <figcaption>Dashed lines: only when you ask for an explanation. Answers must match a strict schema.</figcaption>
    </figure>

    <h2>Results at a glance</h2>
    <ul class="grid">
      <li class="card"><span class="stat">22 of 22</span> places tried to hide code from the scanners no longer work. Several did in the
        first version.</li>
      <li class="card"><span class="stat">458</span> backend tests passed on Windows 11 (4 skipped), and 30 of 30 browser checks. The tests
        also pass on Linux.</li>
      <li class="card"><span class="stat">11 of 20</span> AI diagnoses by llama3 were correct, 4 partly correct and 5 wrong.
        <span class="muted">It called every false alarm dangerous. This is why its answers never take effect on their own.</span></li>
    </ul>
    <p>Methods and limits: <a href="{REPO}/blob/main/docs/TESTING.md">testing</a> and
      <a href="{REPO}/blob/main/evaluation/README.md">AI evaluation</a>. An AI assistant wrote and graded the evaluation cases.</p>

    <h2>How AI tools were used</h2>
    <p>I designed and directed the project, and I reviewed and tested it. An AI coding assistant (Claude) wrote much of the code and
      the screenshots.</p>
"""

SECURITY = f"""
    <h1>Security design</h1>
    <p class="lead">RepoGuardian AI reads code that may be hostile. It treats every imported repository as an attack, and every
      answer of the AI model as possibly wrong.</p>

    <h2>Main protections</h2>
    <ul class="grid">
      <li class="card"><h3>Never runs the code</h3><p>Nothing from the repository is executed, imported or installed. Tests use files
        that would leave a marker if they ever ran.</p></li>
      <li class="card"><h3>Hostile archives</h3><p>Path tricks, links, reserved Windows names, zip bombs and floods of entries are
        refused. Limits count the bytes really read, not the sizes the archive claims.</p></li>
      <li class="card"><h3>Nothing can hide</h3><p>Settings, ignore files and suppression comments inside the repository have no
        effect. Files a tool could not read are named.</p></li>
      <li class="card"><h3>Isolated tools</h3><p>Ruff, Bandit and the Python parser run in separate processes with limits. A file that
        crashes one of them costs only that file.</p></li>
      <li class="card"><h3>Closed server</h3><p>It listens on 127.0.0.1 only, checks the host name and refuses requests from other
        websites. Repository text is shown as text, never as page code.</p></li>
      <li class="card"><h3>Local AI only</h3><p>The model must be on the same computer, and Ollama's cloud models are refused. Secrets are
        removed from the prompt as well as possible.</p></li>
    </ul>

    <h2>What the review found</h2>
    <p>Before publication, the tool was attacked on purpose by an AI assistant (Claude). This is not a professional security audit.</p>
    <ul class="grid">
      <li class="card"><span class="stat">4</span> serious problems in the first version, all fixed.</li>
      <li class="card"><span class="stat">8</span> medium problems, in code and documents.</li>
      <li class="card"><span class="stat">3</span> more found later by the new tests, all fixed.</li>
    </ul>
    <p>Examples:</p>
    <ul>
      <li>Code in a folder called <code>.eggs</code> was skipped by both scanners without a warning. The claim that a repository cannot
        hide findings was false.</li>
      <li>One deeply nested file made Ruff crash, and all its results for the whole repository were lost.</li>
      <li>A hostile file could crash Python's own parser, and with it the application.</li>
      <li>An archive with 700,000 entries took 28 seconds and about 400 MB of memory before it was refused. Now it takes 0.15 seconds.</li>
    </ul>

    <h2>What remains</h2>
    <p>A flaw in Ruff, Bandit or Python's ZIP module could still be used by a hostile file. Some secrets will be missed when prompts are
      cleaned. Any program on the same computer can use the local server, so do not run it on a shared machine.</p>

    <h2>Read more</h2>
    <ul>
      <li><a href="{REPO}/blob/main/docs/SECURITY.md">docs/SECURITY.md</a>: protections, remaining risks and how to report a
        vulnerability.</li>
      <li><a href="{REPO}/blob/main/docs/REVIEW.md">docs/REVIEW.md</a>: the full review and the status of every finding.</li>
    </ul>
"""

SHOTS = [
    ("overview", "Overview", "Totals, findings by severity, recent scans and the state of each analyzer."),
    ("findings", "Findings Explorer", "A finding about eval, with its code, the reason for its severity and the review status."),
    ("ai-explanation", "AI explanation", "A real answer of llama3 on a laptop. It is marked as AI-generated and unverified."),
    ("fix-studio", "Fix Studio", "A fix written without the model, with its structural checks and its diff. It is approved but never applied."),
    ("scan", "New Scan", "Each scan shows how many files every tool read."),
    ("analytics", "Analytics", "Distributions over the stored scans."),
]
CREDIT = """The reviewed project is <a href="https://github.com/bottlepy/bottle">Bottle</a>, a Python web framework by Marcel
      Hellkamp and contributors, published under the MIT License."""


def screenshots() -> str:
    figures = "\n".join(
        f"""    <h2>{title}</h2>
    <figure>
      <img src="images/{name}.png" width="1360" height="850" loading="lazy" alt="{title} screen of RepoGuardian AI">
      <figcaption>{text}</figcaption>
    </figure>"""
        for name, title, text in SHOTS
    )
    return f"""
    <h1>Screenshots</h1>
    <p class="lead">Taken on Windows 11 on 23 December 2026, with real tools and a real public repository.</p>
    <p>{CREDIT}</p>
{figures}
"""


def example(report: dict) -> str:
    scan, findings = report["scan"], report["findings"]
    order = ["high", "medium", "low", "info"]
    counts = {s: sum(f["severity"] == s for f in findings) for s in order}
    tools = "\n".join(
        f'          <tr><td>{esc(a["tool"])}</td><td>{esc(a["version"] or "")}</td><td class="num">{a["files_analyzed"]} of '
        f'{a["files_analyzed"] + a["files_missed"]}</td><td class="num">{a["finding_count"]}</td></tr>'
        for a in scan["analyzers"]
    )
    rows = "\n".join(
        f'          <tr><td>{esc(f["severity"])}</td><td>{esc(f["tool"])} {esc(f["rule_id"])}</td>'
        f'<td><code>{esc(f["file_path"])}:{f["line"]}</code></td><td>{esc(f["message"])}</td>'
        f'<td>{esc(f["review_status"].replace("_", " "))}</td></tr>'
        for f in findings
        if f["severity"] in ("high", "medium")
    )
    cards = "\n".join(f'      <li class="card"><span class="stat">{counts[s]}</span> {s}</li>' for s in order)
    return f"""
    <h1>Example report</h1>
    <p class="lead">RepoGuardian AI reviewed <a href="https://github.com/bottlepy/bottle">bottlepy/bottle</a> on 23 December 2026.</p>
    <p>{CREDIT} <strong>The findings are hints from static analysis tools, not confirmed vulnerabilities in Bottle.</strong> The
      decisions in the last column were made for this example by an AI assistant (Claude).</p>

    <h2>Findings by severity</h2>
    <ul class="grid">
{cards}
    </ul>

    <h2>What each tool read</h2>
    <div class="table-scroll" tabindex="0" role="region" aria-label="Tools table (scrolls sideways on small screens)">
      <table>
        <caption>All {scan["files_analyzed"]} Python files, scanned in {scan["duration_ms"] / 1000:.0f} seconds</caption>
        <thead><tr><th scope="col">Tool</th><th scope="col">Version</th><th scope="col" class="num">Files read</th><th scope="col" class="num">Findings</th></tr></thead>
        <tbody>
{tools}
        </tbody>
      </table>
    </div>

    <h2>High and medium findings</h2>
    <div class="table-scroll" tabindex="0" role="region" aria-label="Findings table (scrolls sideways on small screens)">
      <table>
        <caption>{counts["high"] + counts["medium"]} of {len(findings)} findings; the full report has the rest</caption>
        <thead><tr><th scope="col">Severity</th><th scope="col">Rule</th><th scope="col">Place</th><th scope="col">Message</th><th scope="col">Decision</th></tr></thead>
        <tbody>
{rows}
        </tbody>
      </table>
    </div>
    <p><a href="media/bottle-report.md">Full report (Markdown)</a>, <a href="media/bottle-report.json">full report (JSON)</a>, as
      exported by the app.</p>

@@DECISION@@
"""


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    decision = (SITE.parent / "scripts/demo/example-notes.html").read_text(encoding="utf-8")
    page("index.html", "RepoGuardian AI: review Python code you do not trust",
         "RepoGuardian AI is an open-source, local review tool for Python repositories. It scans code without running it and can ask a local AI model for explanations.", INDEX)
    page("example.html", "Example report - RepoGuardian AI", "A real report by RepoGuardian AI for the public repository Bottle.", example(data).replace("@@DECISION@@", decision.rstrip()))
    page("screenshots.html", "Screenshots - RepoGuardian AI", "Screenshots of RepoGuardian AI reviewing a real public repository.", screenshots())
    page("security.html", "Security design - RepoGuardian AI", "How RepoGuardian AI protects itself against hostile repositories, and what its review found.", SECURITY)
