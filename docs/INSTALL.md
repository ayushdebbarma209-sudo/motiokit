# Install Motiokit

Choose the format your agent can load. The plugin and standalone skill include the engine source and an example project. The single Python archive runs the CLI and MCP server. Use Python 3.10+ for portable rendering. Native macOS rendering also supports Python 3.9. On Windows, substitute `py -3` for `python3` in terminal commands.

## Check the release

Obtain the expected signing fingerprint independently from the release author. From the release directory, compare that fingerprint with the one printed by `ssh-keygen -lf release.pub`. Once it matches, verify the signature on the checksum list and the package hashes using OpenSSH and shasum.

```sh
sed 's/^/motiokit /' release.pub > allowed_signers
ssh-keygen -Y verify -f allowed_signers -I motiokit -n motiokit-release -s SHA256SUMS.sig < SHA256SUMS
shasum -a 256 -c SHA256SUMS
```

Use the packages only after both commands succeed. Keep all four archives together for the full checksum check.

## Connect a plugin host

Extract `motiokit-plugin.zip` into a directory you plan to keep. It contains a local marketplace with one plugin in `plugins/motiokit/`. From the extracted marketplace root, provision the portable renderer and encoder once per Python installation.

```sh
python3 plugins/motiokit/motion.py setup
```

- **Codex** — run `codex plugin marketplace add .` from the extracted marketplace root, then `codex plugin add motiokit@motiokit-tools`. The package includes a portable manifest and a Codex compatibility manifest.
- **Claude Code** — launch `claude --plugin-dir "/absolute/path/to/plugins/motiokit"` from your project. To keep the plugin installed, use `/plugin marketplace add /absolute/path/to/marketplace` and `/plugin install motiokit@motiokit-tools` inside Claude Code.
- **Agent Plugins hosts** — select the directory containing `plugin.json` and `mcp.json`. The portable and Codex manifests select the host's `${PLUGIN_DATA}/projects` directory. Claude Code uses its explicitly supplied project directory. For a specific project folder or a host without these variables, generate the configuration below.

## Connect any local stdio MCP client

Keep `motiokit.pyz` in a stable location. Run the following from your desired project folder. If you have the plugin source, substitute the absolute path to `motion.py` for the archive.

```sh
python3 /path/to/motiokit.pyz setup
python3 /path/to/motiokit.pyz config codex
```

The second command prints a configuration using the current Python interpreter, absolute engine location, and current project directory. Use `--workspace "/path/to/project"` before `config` to choose another directory. Merge the generated entry into the client's existing configuration.

| Client | Config argument | Destination |
| --- | --- | --- |
| Codex | `codex` | TOML MCP server table |
| Claude Code | `claude` | Project `.mcp.json` |
| Cursor | `cursor` | Project `.cursor/mcp.json` |
| Antigravity | `antigravity` | MCP server JSON configuration |
| VS Code | `vscode` | Project `.vscode/mcp.json` |
| Other stdio hosts | `mcp` | JSON `mcpServers` entry |

For a client with separate command and argument fields, use your Python executable as the command and pass the absolute archive path, `--workspace`, the project directory and `serve` as individual arguments. Allow enough time for the first compilation and video export. After connecting, ask the agent to use `get_capabilities` and confirm the project directory.

## Use a standalone skill

Extract `motiokit-skill.zip` into the agent's skills directory so it contains `motiokit/SKILL.md`. Run `python3 /path/to/motiokit/scripts/motion.py setup` for portable rendering. The skill includes the CLI and authoring guidance. It can run through an agent that has terminal access.

## Use a terminal or npm

Run `python3 /path/to/motiokit.pyz get_capabilities` from any project. Pass a tool name and a JSON object, or `-` to read JSON from stdin. The npm tarball also provides two launchers for Node 18+ environments with Python. From the project where you want the launchers, run the following.

```sh
npm install --no-save /path/to/motiokit-0.3.0.tgz
npx --no-install motiokit setup
npx --no-install motiokit get_capabilities
```

Use `motiokit-mcp --workspace "/path/to/project"` to start the stdio server. Set `MOTIOKIT_PYTHON` to select the Python executable used by the npm launchers.

## Rendering dependencies

`setup` uses pip's hash checking mode with the packaged `requirements.lock`. It installs binary wheels for resvg-py on Python 3.10+ and imageio-ffmpeg on Python 3.9+. It stores them under `~/.motiokit/`, grouped by release, operating system, CPU and Python version. Set `MOTIOKIT_DATA` consistently at setup and launch to select a private absolute directory outside the workspace. Setup requires matching wheels for your Python and OS.

The default engine selects Swift on a Mac with Swift available, and resvg elsewhere. Set `MOTIOKIT_RENDERER=portable` to select resvg explicitly. For H.264 export, use the installed imageio-ffmpeg binary, a system FFmpeg with libx264, or an absolute path outside the workspace in `MOTIOKIT_FFMPEG`. A Mac with Swift and a working H.264 encoder can use the native path without downloading wheels. After changing renderers or versions, review a fresh preview.
