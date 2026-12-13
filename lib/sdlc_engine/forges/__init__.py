"""Forge adapters (0029): what the CI audit reads from the forge under the team profile. Imported only by
`sdlc validate --ci` when the base's profile is `team` (`select` picks GitHub or GitLab, 0030); no hook path imports
this package."""

FORGES = ("github", "gitlab")
CHOOSE = (
    "set AIOPS_FORGE=github or AIOPS_FORGE=gitlab in the audit job's environment (GitHub Actions sets "
    "GITHUB_ACTIONS=true and GitLab CI sets GITLAB_CI=true on their own)"
)


def select(env):
    """The ForgeAdapter for this CI (0030 R-4): AIOPS_FORGE (`github` | `gitlab`) wins; else GITLAB_CI=true is
    GitLab and GITHUB_ACTIONS=true is GitHub. None, both, or another name raises ForgeError: under team the audit
    then fails closed."""
    from .github import ForgeError

    name = env.get("AIOPS_FORGE") or ""
    if name and name not in FORGES:
        raise ForgeError(f"AIOPS_FORGE={name[:40]!r} names no forge this engine reads", CHOOSE)
    if not name:
        gitlab, github = env.get("GITLAB_CI") == "true", env.get("GITHUB_ACTIONS") == "true"
        if gitlab and github:
            raise ForgeError("both GITLAB_CI and GITHUB_ACTIONS are set, so the forge is ambiguous", CHOOSE)
        if not (gitlab or github):
            raise ForgeError("no forge detected: neither GITLAB_CI nor GITHUB_ACTIONS is true", CHOOSE)
        name = "gitlab" if gitlab else "github"
    if name == "gitlab":
        from .gitlab import GitLabForge

        return GitLabForge(env)
    from .github import GitHubForge

    return GitHubForge(env)
