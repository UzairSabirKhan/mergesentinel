"""Outbound HTTP adapters: GitHub REST (D-102, D-176) and the Clerk Backend API (D-135, D-204)."""

import httpx

GITHUB_API_VERSION = "2026-03-10"  # D-176
CLERK_API = "https://api.clerk.com/v1"


class GitHubError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"GitHub {status}: {message}")
        self.status = status


class ClerkError(Exception):
    pass


class GitHubClient:
    def __init__(
        self,
        token: str,
        api_url: str = "https://api.github.com",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=api_url,
            transport=transport,
            timeout=30.0,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
            },
        )

    def _call(self, method: str, path: str, body: dict | None = None) -> httpx.Response:
        response = self._http.request(method, path, json=body)
        if response.status_code >= 400 and response.status_code != 404:
            message = response.json().get("message", "") if response.content else ""
            raise GitHubError(response.status_code, message)
        return response

    def get_repo(self, full_name: str) -> dict:
        response = self._call("GET", f"/repos/{full_name}")
        if response.status_code == 404:
            raise GitHubError(404, "repository not found or not visible to this token")
        return response.json()

    def get_pull(self, full_name: str, number: int) -> dict:
        response = self._call("GET", f"/repos/{full_name}/pulls/{number}")
        if response.status_code == 404:
            raise GitHubError(404, "pull request not found")
        return response.json()

    def create_comment(self, full_name: str, number: int, body: str) -> int:
        return self._call(
            "POST", f"/repos/{full_name}/issues/{number}/comments", {"body": body}
        ).json()["id"]

    def update_comment(self, full_name: str, comment_id: int, body: str) -> bool:
        """False when the comment no longer exists; the caller posts a new one (D-244)."""
        response = self._call(
            "PATCH", f"/repos/{full_name}/issues/comments/{comment_id}", {"body": body}
        )
        return response.status_code != 404

    def register_webhook(self, full_name: str, url: str, secret: str) -> int:
        config = {"url": url, "content_type": "json", "secret": secret, "insecure_ssl": "0"}
        body = {"name": "web", "active": True, "events": ["pull_request"], "config": config}
        response = self._call("POST", f"/repos/{full_name}/hooks", body)
        if response.status_code == 404:
            raise GitHubError(404, "repository not found or no admin access (D-167)")
        return response.json()["id"]


class ClerkClient:
    def __init__(self, secret_key: str, transport: httpx.BaseTransport | None = None) -> None:
        if not secret_key:
            raise ClerkError("CLERK_SECRET_KEY is not set")
        self._http = httpx.Client(
            base_url=CLERK_API,
            transport=transport,
            timeout=15.0,
            headers={"Authorization": f"Bearer {secret_key}"},
        )

    def github_token(self, user_id: str) -> str:
        """The user's GitHub OAuth token, through Clerk's custom GitHub credentials (D-135)."""
        # Clerk's docs show both 'oauth_github' (Backend API) and 'github' (SDK); try both.
        for provider in ("oauth_github", "github"):
            response = self._http.get(f"/users/{user_id}/oauth_access_tokens/{provider}")
            if response.status_code not in (400, 404, 422):
                break
        if response.status_code >= 400:
            raise ClerkError(f"Clerk {response.status_code}: {response.text[:200]}")
        body = response.json()
        tokens = body.get("data", []) if isinstance(body, dict) else body
        if not tokens or not tokens[0].get("token"):
            raise ClerkError(f"no GitHub token for {user_id}; sign in with GitHub again (D-226)")
        return tokens[0]["token"]
