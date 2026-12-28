# Local AI Privacy

For folders an AI must **never** read, run agents under a separate, unprivileged
account denied access by the OS, or in a VM that only receives approved files.
Keep other copies, backups, cloud credentials and host-side tools out of reach.
Use the rules below as a second layer against accidental reads.

## Configure Local Rules

Use Python 3.13 or 3.14 from the checkout. Close the clients before updating
their settings. No setup, Stow package or shell startup runs these commands.

1. Run `task ai:init` to create `~/.mycelio-private/ai-folders.txt`.
2. Edit that file locally in a plain text editor. Enter one absolute folder per
   line in UTF-8, with no quotes, variables or wildcards. Use a neutral parent
   such as `D:\Restricted` on Windows or `/srv/restricted` on Linux. Use the
   real paths as seen by each OS, including separate paths inside WSL.
3. Run `task ai:check`. A pending update returns a nonzero status without writing.
4. Run `task ai:apply`, then `task ai:check` again. Restart the clients and
   verify their active settings before using them.

Without Task, use the same commands directly. On macOS and Linux use `python3`
if needed. Append `--tool codex` or `--tool claude` to check or apply just one.

```sh
python -I source/bin/ai_privacy.py init
# Edit the local file before continuing.
python -I source/bin/ai_privacy.py check
python -I source/bin/ai_privacy.py apply
python -I source/bin/ai_privacy.py check
```

The helper checks path syntax without opening the listed folders. It only
prints status or errors. The list and both clients' configs contain **plaintext
paths**. [Claude auto mode can see deny rules](https://code.claude.com/docs/en/auto-mode-config#claude-can-read-your-deny-rules).
Keep names, settings, logs and editor backups private. Do not sync or Stow
these files. Stow manages shared dotfiles and Aliae initializes shell aliases.
Neither needs to see the private list.

## What Changes

- **Codex** gets a default `mycelio-private` permission profile in
  `~/.codex/config.toml`. It extends `:workspace` for workspace edits, denies
  broad root access, allows minimal runtime paths and explicitly denies listed
  folders. Workspace writes and inherited temporary directory access remain.
  This can restrict tools installed outside the workspace. Existing legacy
  sandbox settings or a different default profile require manual review.
- **Claude Code** gets `Read` and `Edit` deny rules for the folders and their
  contents in `~/.claude/settings.json`. The helper preserves other settings
  and reformats JSON when adding rules. It leaves shell sandbox settings alone.
- Both include the private list directory. Only default config locations and
  regular files outside Git checkouts are supported. Linked files or directories,
  malformed configs and empty lists stop the update. Both configs are validated
  before writing. Each file is installed separately. If interrupted, run
  `check` and retry `apply`. The Python commands exit 0 for success, 1 for
  pending changes and 2 for errors.

Removing a line **does not revoke an existing deny**. To remove a restriction,
edit the local list and the corresponding rules in both settings files. To
uninstall, also remove the generated `default_permissions` and
`permissions.mycelio-private.*` keys and the private list directory rules.
Review existing rules before deleting anything.

## Verify Access

Use disposable test files. Put an allowed file in a clean workspace and a
second file in a test folder on the list. First confirm the files exist as the
owner. Verify the agent account can read the first file and access to the second
is denied even by full path. Check both direct file tools and shell commands.
A missing command, broken sandbox or a model declining a request proves nothing.

- Use a current Codex CLI (0.171.0 or later). Verify the active profile in
  `/status`. Avoid legacy `--sandbox` or `sandbox_mode`, full access and
  approvals outside the sandbox. Windows needs MXC or the elevated sandbox.
  Never open a workspace inside an excluded folder. A more specific grant
  can reopen a subtree. See [Codex permissions](https://developers.openai.com/codex/permissions/)
  and [Windows sandbox](https://developers.openai.com/codex/windows/).
- Check Claude Code's `/permissions`. [File rules](https://code.claude.com/docs/en/permissions)
  can miss indirect shell reads. Review [shell sandboxing](https://code.claude.com/docs/en/sandboxing)
  where supported. Restrict MCP servers, IDE extensions, sync services and
  cloud connections independently. The helper cannot revoke prior uploads.

## Windows Sandbox

For a disposable online session, enable [Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/)
on a supported Windows 11 edition with virtualization. Use 23H2 or later for
[environment variables in mapped folders](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-configure-using-wsb-file).

1. Create an empty `%USERPROFILE%\AI-Workspace` on the host. Copy in only
   approved inputs. Exclude links, credentials, repository history and secrets.
2. Open `source\windows\sandbox\ai-workspace.wsb`. The guest receives that
   folder read-only at `C:\Workspace`. Clipboard, camera, microphone and printer
   redirection are disabled.
3. Run the AI tool **inside the guest**. Copy the approved files elsewhere
   inside the guest for editing. Closing the sandbox discards guest changes.

Networking stays enabled. The guest can upload everything mapped into it and
may reach local network services. Keep private accounts, network shares and
host tool servers inaccessible. This configuration does nothing to an agent
already running on the host.
