# Local Reactive Resume

The VS Code job application skill uses a self-hosted Reactive Resume MCP
server. This setup keeps the application and database on an internal Docker
network and uses a separate reverse proxy bound to loopback. The proxy also
joins an ordinary Docker network for host port forwarding. Browser assets, the
proxy, and the AI host may have their own network behavior; this is not a
guarantee that the entire workflow is offline.

## Requirements and initial setup

Install Docker with Compose. The application and PostgreSQL images require
disk space and memory; see the [official Docker guide](https://docs.rxresu.me/self-hosting/docker)
for current requirements. The commands below run from the SAGE repository.
Check that port `39176` is free before starting and never connect this
configuration to a different service occupying that port.

Prepare a read-only font mirror at `~/.sage/reactive-resume/font-mirror`
before starting Compose. Follow the [font mirror guide](https://docs.rxresu.me/self-hosting/fonts)
using a source checkout matching the Compose image version. For an English
subset, select `IBM Plex Serif` and `Fira Sans Condensed` with `--locale en-US`;
the official tool includes required fallbacks and license notices. A subset
does not support every template font or language; prepare the full catalog if
those are needed. Do not overwrite an existing mirror in place.

Create `~/.sage/reactive-resume/.env` with owner-only permissions. It must
contain `POSTGRES_PASSWORD`, `AUTH_SECRET`, and `ENCRYPTION_SECRET`, each a
separately generated random hexadecimal string of at least 32 characters.
The encryption secret is needed by the dashboard even when no AI provider is
configured. Keep this file and all three
values private and stable; do not put them in the repository or chat. Do not
replace an existing environment file, because changing the secrets can make
the database or encrypted account data inaccessible.

```sh
docker compose --project-name sage-reactive-resume \
  --env-file "$HOME/.sage/reactive-resume/.env" \
  -f integrations/reactive-resume/compose.yml \
  up -d --wait --wait-timeout 180
curl -fsS http://127.0.0.1:39176/api/health
```

Open `http://127.0.0.1:39176` and create the local account yourself. Use the
MCP server controls in VS Code to authenticate `reactiveResume` with that
account. The workspace configuration uses OAuth and contains no API key.
Verify that the session can list its permitted tools before importing a
resume. The configuration alone does not establish an authenticated
connection.

Review the OAuth consent screen and the account's **Connected applications**
page. VS Code may request account-wide write and delete permissions even though
the MCP configuration exposes only the selected resume tools. The tool
allowlist is not a restriction on the underlying OAuth credential. Disconnect
the application if its granted permissions are unacceptable.

After creating your account, set `FLAG_DISABLE_SIGNUPS=true` in the same
private environment file and rerun the Compose `up` command. This prevents
additional local account registrations without disabling existing accounts.

Import the original resume locally and review the imported fields before
creating it. Keep the original unchanged. Do not configure cloud AI providers
or use the hosted Reactive Resume service for this workflow. The MCP
configuration exposes only resume creation, reading, copying, patching, and
PDF export tools. It does not expose application submission or account
management tools, but it does not narrow the OAuth grant.

## Use and maintenance

The font mirror is reachable from the browser through the loopback proxy and
from the app through a sidecar sharing the app's internal network namespace.
The mirror URL is the same in both contexts. The app and database remain on
the internal network. If the mirror is incomplete or a requested font is not
available, report the export failure and prepare the missing fonts rather
than sending resume data to an external renderer.

The worker should duplicate the original resume for each job, make supported
changes, export a neutral-named PDF to the user's chosen Desktop directory,
and verify the actual output. If the local server, authentication, browser
tools, or PDF checks are unavailable, report the limitation instead of
silently switching services or claiming a completed package.

To stop the service without deleting its data:

```sh
docker compose --project-name sage-reactive-resume \
  --env-file "$HOME/.sage/reactive-resume/.env" \
  -f integrations/reactive-resume/compose.yml stop
```

The database and uploaded files are stored in Docker volumes. Back up those
volumes and the private environment file before upgrades; never delete the
volumes merely to troubleshoot. Update the version-pinned image and font
mirror together. See the [official MCP guide](https://docs.rxresu.me/guides/using-the-mcp-server)
for account and connection details.
