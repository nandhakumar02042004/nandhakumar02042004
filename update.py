import os
import json
import re
import textwrap
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from html import escape
from urllib.request import Request, urlopen
from urllib.error import HTTPError

USERNAME = "nandhakumar02042004"
TOKEN = os.getenv("GH_TOKEN")

if not TOKEN:
    raise SystemExit("PROFILE_TOKEN is missing")

API = "https://api.github.com"

languages = Counter()
technologies = set()
workflows = Counter()
repositories = Counter()

# Technology detection

TECH_MAP = {
    "react": "React.js",
    "next": "Next.js",
    "vue": "Vue.js",
    "@angular/core": "Angular",
    "vite": "Vite",
    "tailwindcss": "Tailwind CSS",
    "bootstrap": "Bootstrap",
    "express": "Express.js",
    "@nestjs/core": "NestJS",
    "mongoose": "MongoDB",
    "mysql2": "MySQL",
    "pg": "PostgreSQL",
    "prisma": "Prisma",
    "typescript": "TypeScript",
    "framer-motion": "Framer Motion",
    "gsap": "GSAP",
    "redux": "Redux",
    "@reduxjs/toolkit": "Redux Toolkit",
    "firebase": "Firebase",
    "@supabase/supabase-js": "Supabase",
    "@shopify/shopify-api": "Shopify",
    "@wordpress/scripts": "WordPress",
    "three": "Three.js",
    "react-native": "React Native",
}

PYTHON_MAP = {
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "sqlalchemy": "SQLAlchemy",
    "psycopg2": "PostgreSQL",
    "psycopg2-binary": "PostgreSQL",
    "asyncpg": "PostgreSQL",
    "pymongo": "MongoDB",
    "pymysql": "MySQL",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "pydantic": "Pydantic",
    "redis": "Redis",
    "celery": "Celery",
}

# GitHub API

def api(path, payload=None):

    request = Request(
        API + path,
        data=json.dumps(payload).encode() if payload else None,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "GitHub-Profile-Dashboard",
        },
    )

    try:
        with urlopen(request, timeout=60) as response:
            return json.load(response)

    except HTTPError as error:
        if (
            error.code in (403, 404)
            and "/actions/" in path
            and error.headers.get("X-RateLimit-Remaining") != "0"
        ):
            return None

        raise SystemExit(
            f"GitHub API error {error.code}. "
            "Check token permissions, SSO and rate limits."
        )


# Repository manifest locations

folders = [
    "",
    "frontend/",
    "backend/",
    "client/",
    "server/",
    "admin/",
    "web/",
    "api/",
    "apps/web/",
    "apps/api/",
]

files = [
    "package.json",
    "requirements.txt",
    "pyproject.toml",
    "composer.json",
    "Dockerfile",
]

paths = [
    folder + filename
    for folder in folders
    for filename in files
]

fields = " ".join(
    f'f{i}:object(expression:"HEAD:{path}")'
    '{... on Blob{text}}'
    for i, path in enumerate(paths)
)

# Include accessible personal, private, collaborator
# and organization repositories.

QUERY = """
query($cursor:String) {
  viewer {
    login

    organizations(first:1) {
      totalCount
    }

    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalPullRequestReviewContributions

      contributionCalendar {
        totalContributions

        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }

    repositories(
      first:5,
      after:$cursor,
      affiliations:[
        OWNER,
        COLLABORATOR,
        ORGANIZATION_MEMBER
      ]
    ) {
      totalCount

      pageInfo {
        hasNextPage
        endCursor
      }

      nodes {
        id
        nameWithOwner
        visibility
        isFork
        isArchived
        stargazerCount
        forkCount

        owner {
          login
          __typename
        }

        languages(
          first:50,
          orderBy:{
            field:SIZE,
            direction:DESC
          }
        ) {
          edges {
            size
            node {
              name
            }
          }
        }

        MANIFEST_FIELDS
      }
    }
  }
}
""".replace("MANIFEST_FIELDS", fields)


# Detect frameworks and technologies

def detect_technologies(repo):

    for index, path in enumerate(paths):

        content = (
            repo.get(f"f{index}") or {}
        ).get("text") or ""

        if not content:
            continue

        if path.endswith("package.json"):

            try:
                package = json.loads(content)
            except ValueError:
                continue

            if not isinstance(package, dict):
                continue

            dependencies = set()

            for section in [
                "dependencies",
                "devDependencies",
                "peerDependencies",
                "optionalDependencies",
            ]:
                values = package.get(section) or {}

                if isinstance(values, dict):
                    dependencies.update(values.keys())

            if dependencies:
                technologies.add("Node.js")

            for key, name in TECH_MAP.items():
                if key in dependencies:
                    technologies.add(name)

        elif path.endswith(
            ("requirements.txt", "pyproject.toml")
        ):

            content = re.sub(
                r"#.*", "", content.lower()
            )

            for key, name in PYTHON_MAP.items():

                if re.search(
                    rf"(?<![\w-]){re.escape(key)}(?![\w-])",
                    content,
                ):
                    technologies.add(name)

        elif path.endswith("composer.json"):

            if "wordpress" in content.lower():
                technologies.add("WordPress")

            if "laravel/framework" in content.lower():
                technologies.add("Laravel")

        elif path.endswith("Dockerfile"):
            technologies.add("Docker")


# GitHub Actions workflow analytics

def get_workflows(repo_name):

    page = 1

    while True:

        result = api(
            f"/repos/{repo_name}/actions/workflows"
            f"?per_page=100&page={page}"
        )

        if result is None:
            workflows["unavailable"] += 1
            return

        items = result.get("workflows", [])

        for workflow in items:

            workflows["total"] += 1

            if workflow["state"] == "active":
                workflows["active"] += 1
            else:
                workflows["disabled"] += 1

            workflow_id = workflow["id"]

            result_runs = api(
                f"/repos/{repo_name}/actions/workflows/"
                f"{workflow_id}/runs?per_page=1"
            )

            if result_runs is None:
                workflows["unknown"] += 1
                continue

            runs = result_runs.get("workflow_runs", [])

            if not runs:
                workflows["never_run"] += 1
                continue

            latest = runs[0]

            status = (
                latest.get("conclusion")
                or latest.get("status")
                or "unknown"
            )

            workflows[status] += 1

        if len(items) < 100:
            break

        page += 1


# Collect GitHub data

def fetch_data():

    cursor = None
    seen = set()
    github_user = None

    while True:

        response = api(
            "/graphql",
            {
                "query": QUERY,
                "variables": {
                    "cursor": cursor
                },
            },
        )

        if response.get("errors"):
            raise SystemExit(
                "GraphQL error. Check PROFILE_TOKEN, "
                "organization access and API limits."
            )

        github_user = response["data"]["viewer"]

        if github_user["login"].lower() != USERNAME.lower():
            raise SystemExit("Incorrect GitHub account token")

        repo_data = github_user["repositories"]

        for repo in repo_data["nodes"]:

            if repo["id"] in seen:
                continue

            seen.add(repo["id"])

            repositories["total"] += 1
            repositories[repo["visibility"]] += 1

            if repo["owner"]["login"].lower() == USERNAME.lower():
                repositories["personal"] += 1

            if repo["owner"]["__typename"] == "Organization":
                repositories["organization"] += 1

            if repo["isFork"]:
                repositories["forked"] += 1

            if repo["isArchived"]:
                repositories["archived"] += 1

            repositories["stars"] += repo["stargazerCount"]
            repositories["forks"] += repo["forkCount"]

            for language in repo["languages"]["edges"]:

                name = language["node"]["name"]
                size = language["size"]

                languages[name] += size

            detect_technologies(repo)

            get_workflows(repo["nameWithOwner"])

        page_info = repo_data["pageInfo"]

        if not page_info["hasNextPage"]:
            break

        cursor = page_info["endCursor"]

    if len(seen) != repo_data["totalCount"]:
        raise SystemExit(
            "Repository list changed. Retry workflow."
        )

    return github_user


# SVG dashboard design

def generate_dashboard(user):

    contributions = user["contributionsCollection"]

    calendar = contributions["contributionCalendar"]

    organization_count = user["organizations"]["totalCount"]

    svg = []

    WHITE = "#F0F6FC"
    BLUE = "#58A6FF"
    CYAN = "#67E8F9"
    GREEN = "#3FB950"
    RED = "#F85149"
    PURPLE = "#BC8CFF"
    MUTED = "#8B949E"
    CARD = "#161F2E"

    def rect(x, y, w, h, color=CARD, radius=10):

        svg.append(
            f'<rect x="{x}" y="{y}" '
            f'width="{w}" height="{h}" '
            f'rx="{radius}" fill="{color}"/>'
        )

    def text(x, y, value, size=17, color=WHITE, weight=400):

        svg.append(
            f'<text x="{x}" y="{y}" '
            f'font-size="{size}" '
            f'font-weight="{weight}" '
            f'fill="{color}">'
            f'{escape(str(value))}</text>'
        )

    def heading(y, title):

        rect(25, y - 20, 4, 25, BLUE, 2)

        text(42, y, title, 23, WHITE, 600)

    def cards(y, data):

        for index, item in enumerate(data):

            title, value, color = item

            x = 25 + (index % 4) * 230
            top = y + (index // 4) * 100

            rect(x, top, 215, 86)

            text(x + 15, top + 28, title, 16, MUTED)

            text(
                x + 15,
                top + 67,
                f"{value:,}",
                30,
                color,
                600,
            )

        return y + ((len(data) + 3) // 4) * 100

    # Technology stack

    heading(42, "Technology Stack")

    stack = sorted(
        technologies | set(languages.keys())
    )

    lines = textwrap.wrap(
        "  •  ".join(stack)
        or "No technologies detected",
        width=76,
        break_long_words=False,
    )

    y = 82

    for line in lines:

        text(25, y, line, 18, CYAN)
        y += 30

    # Repository overview

    y += 35

    heading(y, "Repository Overview")

    y = cards(
        y + 22,
        [
            ("Total Repositories", repositories["total"], BLUE),
            ("Organizations", organization_count, PURPLE),
            ("Public Repositories", repositories["PUBLIC"], GREEN),
            ("Private Repositories", repositories["PRIVATE"], CYAN),

            ("Personal Repos", repositories["personal"], BLUE),
            ("Organization Repos", repositories["organization"], PURPLE),
            ("Forked Repos", repositories["forked"], GREEN),
            ("Internal Repos", repositories["INTERNAL"], CYAN),
        ],
    )

    # Contribution analytics

    y += 35

    heading(y, "GitHub Activity · Past Year")

    y = cards(
        y + 22,
        [
            (
                "Contributions",
                calendar["totalContributions"],
                GREEN,
            ),
            (
                "Commit Contributions",
                contributions["totalCommitContributions"],
                BLUE,
            ),
            (
                "Pull Requests",
                contributions["totalPullRequestContributions"],
                PURPLE,
            ),
            (
                "Issues",
                contributions["totalIssueContributions"],
                CYAN,
            ),
            (
                "Code Reviews",
                contributions["totalPullRequestReviewContributions"],
                GREEN,
            ),
            (
                "Languages",
                len(languages),
                BLUE,
            ),
            (
                "Technologies",
                len(technologies),
                PURPLE,
            ),
            (
                "Archived Repos",
                repositories["archived"],
                CYAN,
            ),
        ],
    )

    # Contribution heatmap

    y += 35

    heading(y, "Contribution Heatmap")

    months = Counter()

    y += 25

    for week_index, week in enumerate(calendar["weeks"]):

        days = week["contributionDays"]

        for day_index, day in enumerate(days):

            count = day["contributionCount"]

            months[day["date"][:7]] += count

            if count == 0:
                color = "#212B38"
            elif count <= 3:
                color = "#0E4429"
            elif count <= 7:
                color = "#006D32"
            elif count <= 15:
                color = "#26A641"
            else:
                color = "#39D353"

            offset = (
                7 - len(days)
                if week_index == 0
                else 0
            )

            rect(
                25 + week_index * 17,
                y + (day_index + offset) * 17,
                14,
                14,
                color,
                3,
            )

    # Monthly graph

    y += 170

    heading(y, "Monthly Contributions")

    text(
        510,
        y,
        "Languages by Code Size",
        21,
        WHITE,
        600,
    )

    month_list = sorted(months)[-12:]

    maximum = max(
        [months[m] for m in month_list] + [1]
    )

    for index, month in enumerate(month_list):

        value = months[month]

        height = 130 * value / maximum

        x = 30 + index * 37

        rect(
            x,
            y + 175 - height,
            22,
            height,
            BLUE,
            4,
        )

        text(
            x,
            y + 165 - height,
            value,
            12,
            CYAN,
        )

        month_name = datetime.strptime(
            month, "%Y-%m"
        ).strftime("%b")

        text(
            x,
            y + 196,
            month_name,
            12,
            MUTED,
        )

    # Language donut chart

    total_bytes = sum(languages.values())

    top_languages = languages.most_common(5)

    remaining = total_bytes - sum(
        size for _, size in top_languages
    )

    if remaining > 0:
        top_languages.append(("Other", remaining))

    colors = [
        "#58A6FF",
        "#BC8CFF",
        "#F2CC60",
        "#3FB950",
        "#F778BA",
        "#FF7B72",
    ]

    offset = 0

    if total_bytes:

        for index, (name, size) in enumerate(top_languages):

            percentage = size / total_bytes * 100

            color = colors[index]

            svg.append(
                f'<circle cx="590" cy="{y + 110}" '
                f'r="62" fill="none" '
                f'stroke="{color}" '
                f'stroke-width="22" '
                f'pathLength="100" '
                f'stroke-dasharray="'
                f'{percentage} {100 - percentage}" '
                f'stroke-dashoffset="{-offset}"/>'
            )

            offset += percentage

            text(
                685,
                y + 45 + index * 27,
                f"{name[:18]} {percentage:.1f}%",
                15,
                color,
            )

    else:
        text(515, y + 100, "No language data", 16, MUTED)

    # Workflow analytics

    y += 255

    heading(y, "GitHub Actions & Workflow Analytics")

    y = cards(
        y + 25,
        [
            ("Total Workflows", workflows["total"], BLUE),
            ("Active Workflows", workflows["active"], GREEN),
            ("Disabled Workflows", workflows["disabled"], MUTED),
            ("Latest Success", workflows["success"], GREEN),

            ("Latest Failure", workflows["failure"], RED),
            ("In Progress", workflows["in_progress"], CYAN),
            ("Queued", workflows["queued"], PURPLE),
            ("Cancelled", workflows["cancelled"], RED),

            ("Never Executed", workflows["never_run"], MUTED),
            ("Skipped", workflows["skipped"], BLUE),
            ("Unknown Status", workflows["unknown"], MUTED),
            ("Unavailable Repos", workflows["unavailable"], RED),
        ],
    )

    # Footer

    last_updated = datetime.now(
        timezone.utc
    ).strftime("%d %b %Y · %H:%M UTC")

    y += 25

    text(
        25,
        y,
        f"Last updated · {last_updated}",
        15,
        MUTED,
    )

    text(
        650,
        y,
        "Automated with GitHub Actions",
        15,
        GREEN,
    )

    height = y + 35

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="960" height="{height}" '
        f'viewBox="0 0 960 {height}" '
        f'font-family="Arial, sans-serif">'
        f'<rect width="960" height="{height}" '
        f'rx="15" fill="#0D1117"/>'
        + "".join(svg)
        + "</svg>"
    )


if __name__ == "__main__":

    print("Collecting GitHub analytics...")

    user = fetch_data()

    dashboard = generate_dashboard(user)

    Path("dashboard.svg").write_text(
        dashboard,
        encoding="utf-8",
    )

    print("Dashboard generated successfully.")
