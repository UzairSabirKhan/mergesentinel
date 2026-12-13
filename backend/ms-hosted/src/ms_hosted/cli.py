"""``ms-hosted``: serve the API, run the worker, onboard a repository, make a Fernet key.

All configuration comes from environment variables (settings.py); no secret is a flag.
"""

import argparse
import logging
import sys

from ms_hosted.clients import ClerkClient, GitHubClient
from ms_hosted.db import make_engine
from ms_hosted.onboard import OnboardError, onboard
from ms_hosted.secrets import SecretBox
from ms_hosted.settings import Settings


def _services(settings: Settings) -> dict:
    return {
        "engine": make_engine(settings.database_url),
        "box": SecretBox(settings.fernet_key),
        "clerk": ClerkClient(settings.clerk_secret_key),
        "github": lambda token: GitHubClient(token, settings.github_api_url),
    }


def _onboard(args: argparse.Namespace, settings: Settings) -> int:
    try:
        result = onboard(args.full_name, args.admin, args.tenant, settings=settings,
                         **_services(settings))  # fmt: skip
    except (OnboardError, ValueError) as exc:
        print(f"ms-hosted: onboarding failed: {exc}", file=sys.stderr)
        return 2
    print(f"Onboarded {args.full_name} as {result.repository_id}: "
          f"{result.merges} integration commits recorded, model {result.model_type}")  # fmt: skip
    if result.manual_secret:
        print("The webhook could not be registered (the admin needs admin rights on the "
              "repository). Add it by hand under Settings > Webhooks:")  # fmt: skip
        print(f"  Payload URL: {result.webhook_url}")
        print("  Content type: application/json")
        print(f"  Secret: {result.manual_secret}")
        print("  Events: Pull requests")
    else:
        print(f"Webhook registered: {result.webhook_url}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ms-hosted")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the webhook receiver and dashboard API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    sub.add_parser("worker", help="analyse pending pull requests")
    ob = sub.add_parser("onboard", help="clone a repository, record history, register a webhook")
    ob.add_argument("full_name", help="owner/repo")
    ob.add_argument("--admin", required=True, help="Clerk user id whose GitHub token is used")
    ob.add_argument("--tenant", required=True, help="Clerk organization id that owns it")
    sub.add_parser("new-key", help="print a new MS_FERNET_KEY")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if args.command == "new-key":
        print(SecretBox.new_key())
        return 0
    settings = Settings.from_env()
    if args.command == "onboard":
        return _onboard(args, settings)
    if args.command == "worker":
        from ms_hosted.worker import run_forever

        run_forever(
            settings=settings, **{k: v for k, v in _services(settings).items() if k != "box"}
        )
        return 0
    import uvicorn

    from ms_hosted.app import create_app

    uvicorn.run(create_app(settings), host=args.host, port=args.port, proxy_headers=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
