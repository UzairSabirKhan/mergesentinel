"""GitHub REST and Clerk Backend API clients (D-135, D-176, D-204, D-226, D-244)."""

import json

import httpx
import pytest

from ms_hosted.clients import ClerkClient, ClerkError, GitHubClient, GitHubError


def github(handler) -> GitHubClient:
    return GitHubClient("tok", "https://api.github.test", transport=httpx.MockTransport(handler))


def test_create_and_update_comment() -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            (
                request.method,
                request.url.path,
                request.headers["Authorization"],
                request.headers["X-GitHub-Api-Version"],
                json.loads(request.content),
            )
        )
        return httpx.Response(201 if request.method == "POST" else 200, json={"id": 55})

    client = github(handler)
    assert client.create_comment("demo/httpx", 3, "hello") == 55
    assert client.update_comment("demo/httpx", 55, "again") is True
    assert seen == [
        (
            "POST",
            "/repos/demo/httpx/issues/3/comments",
            "Bearer tok",
            "2026-03-10",
            {"body": "hello"},
        ),
        (
            "PATCH",
            "/repos/demo/httpx/issues/comments/55",
            "Bearer tok",
            "2026-03-10",
            {"body": "again"},
        ),
    ]


def test_update_of_a_deleted_comment_returns_false() -> None:
    client = github(lambda r: httpx.Response(404, json={"message": "Not Found"}))
    assert client.update_comment("demo/httpx", 55, "x") is False  # D-244: caller posts a new one


def test_register_webhook() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/repos/demo/httpx/hooks"
        assert body["events"] == ["pull_request"] and body["config"]["secret"] == "sec"
        assert body["config"]["content_type"] == "json" and body["active"] is True
        return httpx.Response(201, json={"id": 9})

    assert (
        github(handler).register_webhook("demo/httpx", "https://x/webhooks/github/r1", "sec") == 9
    )


def test_errors_are_raised_with_status() -> None:
    with pytest.raises(GitHubError) as exc:
        github(lambda r: httpx.Response(401, json={"message": "Bad credentials"})).get_pull(
            "a/b", 1
        )
    assert exc.value.status == 401


def test_clerk_github_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/users/user_1/oauth_access_tokens/oauth_github"
        assert request.headers["Authorization"] == "Bearer sk_test"
        return httpx.Response(200, json=[{"token": "gho_abc", "provider": "oauth_github"}])

    clerk = ClerkClient("sk_test", transport=httpx.MockTransport(handler))
    assert clerk.github_token("user_1") == "gho_abc"


def test_clerk_paginated_shape_and_missing_token() -> None:
    clerk = ClerkClient(
        "sk",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"data": [{"token": "gho_x"}], "total_count": 1})
        ),
    )
    assert clerk.github_token("u") == "gho_x"
    empty = ClerkClient("sk", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])))
    with pytest.raises(ClerkError, match="no GitHub token"):
        empty.github_token("u")


def test_get_repo() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/encode/httpx"
        return httpx.Response(200, json={"full_name": "encode/httpx", "default_branch": "master"})

    assert github(handler).get_repo("encode/httpx")["default_branch"] == "master"


def test_clerk_falls_back_to_the_bare_provider_name() -> None:
    paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path.endswith("/oauth_github"):
            return httpx.Response(422, json={"errors": [{"code": "unsupported_provider"}]})
        return httpx.Response(200, json=[{"token": "gho_bare"}])

    clerk = ClerkClient("sk", transport=httpx.MockTransport(handler))
    assert clerk.github_token("u") == "gho_bare"
    assert paths == [
        "/v1/users/u/oauth_access_tokens/oauth_github",
        "/v1/users/u/oauth_access_tokens/github",
    ]
