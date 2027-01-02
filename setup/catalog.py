"""Every tool the installer knows, per role: its command-line tool, how to install it on each system,
how to sign in, and where to sign up or read more.

A tool entry:
    label     shown in the checklists
    cli       the command to look for (None: a web service with nothing to install)
    install   {"Darwin"|"Linux"|"Windows"|"npm"|"any": [shell commands]}; "npm" works on every system once
              Node is there, "Linux:apt-get" etc. narrow to a package manager
    needs     other CLIs that must be installed first (e.g. node for npm installs)
    login     a command that signs in interactively (offered after installing)
    token     (secret name, where to create one): an API token the installer can store for the bots
    link      sign-up, download or docs page, printed for anything done by hand
    note      one line shown with the tool

Commands come from each tool's own install docs. A tool with no command for a system gets its link.
"""

# ---- the command-line tools themselves (shared by several roles) ----
CLIS = {
    "brew": {"label": "Homebrew", "cli": "brew",
             "install": {"Darwin": ['/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"']},
             "link": "https://brew.sh"},
    "git": {"label": "git", "cli": "git",
            "install": {"Darwin": ["brew install git"], "Linux:apt-get": ["sudo apt-get update", "sudo apt-get install -y git"],
                        "Linux:dnf": ["sudo dnf install -y git"], "Linux:pacman": ["sudo pacman -S --noconfirm git"],
                        "Linux:zypper": ["sudo zypper install -y git"],
                        "Windows": ["winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements"]},
            "needs": {"Darwin": ["brew"]}, "link": "https://git-scm.com/downloads"},
    "node": {"label": "Node.js and npm", "cli": "node",
             "install": {"Darwin": ["brew install node"], "Linux:apt-get": ["sudo apt-get update", "sudo apt-get install -y nodejs npm"],
                         "Linux:dnf": ["sudo dnf install -y nodejs npm"], "Linux:pacman": ["sudo pacman -S --noconfirm nodejs npm"],
                         "Linux:zypper": ["sudo zypper install -y nodejs npm"],
                         "Windows": ["winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements"]},
             "needs": {"Darwin": ["brew"]}, "link": "https://nodejs.org/en/download"},
    "gh": {"label": "GitHub CLI", "cli": "gh",
           "install": {"Darwin": ["brew install gh"], "Linux:apt-get": ["sudo apt-get update", "sudo apt-get install -y gh"],
                       "Linux:dnf": ["sudo dnf install -y gh"], "Linux:pacman": ["sudo pacman -S --noconfirm github-cli"],
                       "Linux:zypper": ["sudo zypper install -y gh"],
                       "Windows": ["winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements"]},
           "needs": {"Darwin": ["brew"]}, "login": "gh auth login --web && gh auth setup-git",
           "link": "https://cli.github.com"},
}

# ---- tools per role; the first of each role is the team default ----
TOOLS = {
    "agent_runner": {
        "orca": {"label": "Orca", "cli": "orca|orca-ide",
                 "install": {"Darwin": ["brew install --cask stablyai/orca/orca"]}, "needs": {"Darwin": ["brew"]},
                 "link": "https://onorca.dev/download",
                 "note": "Linux and Windows: download it from onorca.dev (Arch: yay -S stably-orca-bin)"},
        "github-actions": {"label": "GitHub Actions with Claude Code (scheduled and event workflows)", "cli": "gh", "uses": ["gh"],
                           "link": "https://github.com/anthropics/claude-code-action",
                           "note": "runs the bots in the code host's CI; no adapter yet, so the installer starts one"},
        "cron-claude": {"label": "cron / launchd running Claude Code headless (claude -p)", "cli": "claude", "uses": ["claude"],
                        "link": "https://docs.claude.com/en/docs/claude-code/overview",
                        "note": "the simplest runner on one machine; no adapter yet, so the installer starts one"},
    },
    "work_tracker": {
        "clickup": {"label": "ClickUp", "cli": None, "token": ("clickup-morphe-token", "ClickUp > avatar > Settings > Apps > API Token"),
                    "link": "https://app.clickup.com"},
        "linear": {"label": "Linear", "cli": None, "token": ("afp-linear-token", "Linear > Settings > Security & access > Personal API keys"),
                   "link": "https://linear.app/settings/account/security"},
        "jira": {"label": "Jira", "cli": "jira", "install": {"Darwin": ["brew install ankitpokhrel/jira-cli/jira-cli"]},
                 "needs": {"Darwin": ["brew"]}, "login": "jira init",
                 "token": ("afp-jira-token", "id.atlassian.com > Security > API tokens (jira-cli reads JIRA_API_TOKEN)"),
                 "link": "https://github.com/ankitpokhrel/jira-cli/releases"},
        "github-projects": {"label": "GitHub Projects", "cli": "gh", "uses": ["gh"], "link": "https://docs.github.com/issues/planning-and-tracking-with-projects"},
        "asana": {"label": "Asana", "cli": None, "token": ("afp-asana-token", "Asana > My settings > Apps > Developer apps > personal access token"),
                  "link": "https://app.asana.com/0/my-apps"},
        "azure-boards": {"label": "Azure Boards", "cli": "az", "uses": ["az"], "link": "https://learn.microsoft.com/azure/devops/boards"},
    },
    "code_host": {
        "github": {"label": "GitHub", "cli": "gh", "uses": ["gh"], "link": "https://github.com"},
        "github-enterprise": {"label": "GitHub Enterprise", "cli": "gh", "uses": ["gh"], "link": "https://docs.github.com/enterprise-server"},
        "gitlab": {"label": "GitLab", "cli": "glab", "install": {"Darwin": ["brew install glab"]}, "needs": {"Darwin": ["brew"]},
                   "login": "glab auth login", "link": "https://gitlab.com/gitlab-org/cli#installation"},
        "bitbucket": {"label": "Bitbucket", "cli": None,
                      "token": ("afp-bitbucket-token", "Bitbucket > Personal settings > App passwords (or API tokens)"),
                      "link": "https://bitbucket.org/account/settings/app-passwords/"},
        "azure-repos": {"label": "Azure Repos", "cli": "az", "uses": ["az"], "link": "https://learn.microsoft.com/azure/devops/repos"},
    },
    "document_store": {
        "notion": {"label": "Notion", "cli": None, "link": "https://www.notion.so", "note": "the bots reach it through their Notion connector"},
        "confluence": {"label": "Confluence", "cli": None,
                       "token": ("afp-confluence-token", "id.atlassian.com > Security > API tokens"),
                       "link": "https://id.atlassian.com/manage-profile/security/api-tokens"},
        "google-docs": {"label": "Google Docs", "cli": None, "link": "https://docs.google.com",
                        "note": "the bots reach it through a Google Drive connector"},
        "coda": {"label": "Coda", "cli": None, "token": ("afp-coda-token", "Coda > Account settings > API settings"),
                 "link": "https://coda.io/account"},
    },
    "error_monitor": {
        "sentry": {"label": "Sentry", "cli": "sentry-cli", "install": {"npm": ["npm install -g @sentry/cli"]},
                   "check": "sentry-cli info",
                   "token_login": {"file": "~/.sentryclirc", "format": "[auth]\ntoken={token}\n", "env": "SENTRY_AUTH_TOKEN",
                                   "where": "sentry.io > avatar > User Auth Tokens > Create New Token"},
                   "link": "https://docs.sentry.io/cli/"},
        "datadog": {"label": "Datadog", "cli": "datadog-ci", "install": {"npm": ["npm install -g @datadog/datadog-ci"]},
                    "token": ("afp-datadog-api-key", "Datadog > Organization settings > API keys"), "link": "https://docs.datadoghq.com"},
        "rollbar": {"label": "Rollbar", "cli": None, "token": ("afp-rollbar-token", "Rollbar > project > Settings > Project access tokens"),
                    "link": "https://rollbar.com"},
        "bugsnag": {"label": "BugSnag", "cli": None, "token": ("afp-bugsnag-token", "BugSnag > Settings > My account > Personal auth tokens"),
                    "link": "https://app.bugsnag.com"},
        "none": {"label": "none", "cli": None},
    },
    "uptime": {
        "betterstack": {"label": "Better Stack", "cli": None, "token": ("afp-betterstack-token", "Better Stack > API tokens"),
                        "link": "https://betterstack.com"},
        "checkly": {"label": "Checkly", "cli": "checkly", "install": {"npm": ["npm install -g checkly"]}, "login": "checkly login",
                    "link": "https://www.checklyhq.com/docs/cli/"},
        "uptimerobot": {"label": "UptimeRobot", "cli": None, "token": ("afp-uptimerobot-key", "UptimeRobot > Integrations & API > Main API key"),
                        "link": "https://uptimerobot.com"},
        "pingdom": {"label": "Pingdom", "cli": None, "token": ("afp-pingdom-token", "Pingdom > Settings > Pingdom API"),
                    "link": "https://my.pingdom.com"},
        "none": {"label": "none", "cli": None},
    },
    "api_reference": {
        "postman": {"label": "Postman", "cli": "postman",
                    "install": {"Darwin": ['curl -o- "https://dl-cli.pstmn.io/install/unix.sh" | sh'],
                                "Linux": ['curl -o- "https://dl-cli.pstmn.io/install/unix.sh" | sh'],
                                "Windows": ['powershell -NoP -c "irm https://dl-cli.pstmn.io/install/win64.ps1 | iex"']},
                    "login": "postman login", "link": "https://learning.postman.com/docs/postman-cli/postman-cli-installation/"},
        "bruno": {"label": "Bruno", "cli": "bru", "install": {"npm": ["npm install -g @usebruno/cli"]}, "link": "https://docs.usebruno.com"},
        "insomnia": {"label": "Insomnia", "cli": "inso", "install": {"npm": ["npm install -g insomnia-inso"]},
                     "link": "https://docs.insomnia.rest/inso-cli/introduction"},
        "none": {"label": "none", "cli": None},
    },
    "preview_host": {
        "cloudflare": {"label": "Cloudflare (Workers and Pages)", "cli": "wrangler", "install": {"npm": ["npm install -g wrangler"]},
                       "login": "wrangler login", "check": "wrangler whoami", "signed_env": "CLOUDFLARE_API_TOKEN", "link": "https://developers.cloudflare.com/workers/wrangler/install-and-update/"},
        "vercel": {"label": "Vercel", "cli": "vercel", "install": {"npm": ["npm install -g vercel"]}, "login": "vercel login",
                   "link": "https://vercel.com/docs/cli"},
        "netlify": {"label": "Netlify", "cli": "netlify", "install": {"npm": ["npm install -g netlify-cli"]}, "login": "netlify login",
                    "link": "https://docs.netlify.com/cli/get-started/"},
        "render": {"label": "Render", "cli": "render",
                   "install": {"Darwin": ["brew update", "brew install render"],
                               "Linux": ["curl -fsSL https://raw.githubusercontent.com/render-oss/cli/refs/heads/main/bin/install.sh | sh"],
                               "Windows": ["winget install render.cli --accept-source-agreements --accept-package-agreements"]},
                   "needs": {"Darwin": ["brew"]}, "login": "render login", "link": "https://render.com/docs/cli"},
        "fly": {"label": "Fly.io", "cli": "fly",
                "install": {"Darwin": ["curl -L https://fly.io/install.sh | sh"], "Linux": ["curl -L https://fly.io/install.sh | sh"],
                            "Windows": ["iwr https://fly.io/install.ps1 -useb | iex"]},
                "login": "fly auth login", "link": "https://fly.io/docs/flyctl/install/"},
        "none": {"label": "none", "cli": None},
    },
    "builder_model": {
        "claude": {"label": "Claude (Claude Code)", "cli": "claude",
                   "install": {"Darwin": ["curl -fsSL https://claude.ai/install.sh | bash"], "Linux": ["curl -fsSL https://claude.ai/install.sh | bash"],
                               "Windows": ["irm https://claude.ai/install.ps1 | iex"]},
                   "link": "https://docs.claude.com/en/docs/claude-code/setup",
                   "note": "the bots use the Claude accounts signed in to Orca (Settings > Accounts)"},
        "codex": {"label": "Codex (OpenAI)", "cli": "codex", "install": {"npm": ["npm install -g @openai/codex"]}, "login": "codex login",
                  "link": "https://developers.openai.com/codex/cli"},
        "gemini": {"label": "Gemini (Gemini CLI)", "cli": "gemini", "install": {"npm": ["npm install -g @google/gemini-cli"]},
                   "login": "gemini", "link": "https://github.com/google-gemini/gemini-cli"},
    },
    "dev_tooling": {
        "agentic-flow": {"label": "agentic-flow workflow (built in, with the BMAD skills)", "cli": None, "builtin": True,
                                "note": "workflow/ in this clone; nothing else to download"},
        "bmad-method": {"label": "BMAD Method", "cli": None, "uses": ["node"], "link": "https://docs.bmad-method.org/start/install-bmad/",
                        "note": "installed per repository: run  npx bmad-method install  in each client repository"},
        "none": {"label": "none", "cli": None},
    },
}
TOOLS["reviewer_model"] = {k: TOOLS["builder_model"][k] for k in ("codex", "claude", "gemini")}
TOOLS["reviewer_model"]["grok"] = {"label": "Grok (xAI Grok CLI)", "cli": "grok", "install": {"npm": ["npm install -g @xai-official/grok"]},
                                   "login": "grok login", "link": "https://docs.x.ai/build/overview",
                                   "note": "second blind reviewer next to Codex; on Linux the read-only sandbox needs bubblewrap"}

# Shared CLIs some tools rely on.
CLIS["az"] = {"label": "Azure CLI (with the azure-devops extension)", "cli": "az",
              "install": {"Darwin": ["brew install azure-cli", "az extension add --name azure-devops"],
                          "Linux:apt-get": ["curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash", "az extension add --name azure-devops"],
                          "Windows": ["winget install -e --id Microsoft.AzureCLI --accept-source-agreements --accept-package-agreements"]},
              "needs": {"Darwin": ["brew"]}, "login": "az login", "link": "https://learn.microsoft.com/cli/azure/install-azure-cli"}

ORDER = ["brew", "git", "node", "gh", "az"]   # shared CLIs first, then tool CLIs in role order


def choices(role):
    return list(TOOLS[role])


def entry(role, tool):
    return TOOLS.get(role, {}).get(tool)


def commands(spec, system, pm=None):
    """Install commands for this system (or None)."""
    ins = spec.get("install") or {}
    if pm and f"{system}:{pm}" in ins:
        return ins[f"{system}:{pm}"]
    return ins.get(system) or ins.get("npm") or ins.get("any")


def needs(spec, system):
    n = list((spec.get("needs") or {}).get(system, []))
    ins = spec.get("install") or {}
    if "npm" in ins and not ins.get(system):
        n.append("node")
    return n


# How a bot in the agent runner reaches each tool (decision 125): "builtin" is one of Orca's own
# connectors; otherwise the vendor's hosted MCP server, added under Custom > Add by URL. Checked
# against each vendor's documentation 2026-12-20. A tool missing here has no connector the bots need.
CONNECTORS = {
    "github": ("builtin", None, "GitHub"),
    "clickup": ("mcp", "https://mcp.clickup.com/mcp", "https://developer.clickup.com/docs/connect-an-ai-assistant-to-clickups-mcp-server"),
    "linear": ("mcp", "https://mcp.linear.app/mcp", "https://linear.app/docs/mcp"),
    "jira": ("mcp", "https://mcp.atlassian.com/v1/mcp/authv2", "https://support.atlassian.com/atlassian-rovo-mcp-server/"),
    "confluence": ("mcp", "https://mcp.atlassian.com/v1/mcp/authv2", "https://support.atlassian.com/atlassian-rovo-mcp-server/"),
    "notion": ("mcp", "https://mcp.notion.com/mcp", "https://developers.notion.com/docs/get-started-with-mcp"),
    "sentry": ("mcp", "https://mcp.sentry.dev/mcp", "https://docs.sentry.io/ai/mcp/"),
    "betterstack": ("mcp", "https://mcp.betterstack.com", "https://betterstack.com/docs/getting-started/integrations/mcp/"),
    "postman": ("mcp", "https://mcp.postman.com/minimal", "https://learning.postman.com/docs/developer/postman-api/postman-mcp-server/postman-mcp-remote-server"),
    "cloudflare": ("mcp", "https://mcp.cloudflare.com/mcp", "https://developers.cloudflare.com/agents/model-context-protocol/"),
}


def connector(tool):
    return CONNECTORS.get(tool)
