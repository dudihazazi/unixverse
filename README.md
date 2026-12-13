# unixverse

Opinionated personal NixOS + Home Manager setup.

This repo is a Nix flake that builds complete NixOS systems (plus Home Manager)
for the hosts defined in `flake.nix`.

The expected local checkout path is `~/devs/unixverse` on all hosts.

## Supported hosts

- `rog-laptop` (regular NixOS install): `hosts/rog-laptop/`
- `wsl` (NixOS on WSL): `hosts/wsl/`

If you’re new to Nix, don’t worry: the steps below start from a fresh install.

## Prerequisites (fresh NixOS)

After you install NixOS (graphical ISO or minimal ISO), boot into your system
and ensure you can run `sudo`.

1. Install git (if it isn’t installed yet):

   `nix-shell -p git`

2. Enable flakes + nix-command (usually required on fresh installs).

   Edit `/etc/nix/nix.conf` and add:

   `experimental-features = nix-command flakes`

   Then restart nix:

   `sudo systemctl restart nix-daemon`

## Install this config (NixOS “bare metal” / normal VM)

These steps apply to the `rog-laptop` style install (i.e. not WSL).

1. Clone this repo (pick a location and stick to it):

   `git clone <YOUR_REPO_URL> ~/devs/unixverse`

2. (Optional but recommended) Review what will change before switching:

   `sudo nixos-rebuild dry-build --flake ~/devs/unixverse#rog-laptop`

3. Apply the configuration:

   `sudo nixos-rebuild switch --flake ~/devs/unixverse#rog-laptop`

4. Reboot if you changed low-level things (bootloader, kernel, display stack):

   `sudo reboot`

### Server and desktop modes

`rog-laptop` boots headless by default. SSH is available over Tailscale, and
the coding UI listens locally; remote access to it requires private Tailscale
Serve or an SSH tunnel. Run `gui-on` to start the COSMIC login screen. To return
to server mode, log out of COSMIC and run `gui-off` from a text console or SSH
session.

The flake configures the services. Tailnet enrollment and grants, client
pairing, and provider sign-in are deployment steps. See the
[`rog-laptop` recovery runbook](docs/rog-laptop-runbook.md) for instructions.

## Install this config (WSL)

This flake also includes a `wsl` NixOS configuration based on `NixOS-WSL`.

1. Follow the upstream NixOS-WSL installation instructions to get a working
   NixOS-WSL instance.

2. Inside WSL, clone this repo:

   `git clone <YOUR_REPO_URL> ~/devs/unixverse`

3. Build/apply the WSL configuration:

   `sudo nixos-rebuild switch --flake ~/devs/unixverse#wsl`

   The WSL host enables lingering for `dizzi21` so its systemd user manager and
   D-Bus stay available during future rebuilds.

## Common workflows

### OpenCode addons

Home Manager registers `oh-my-opencode-slim@3.0.6` on both hosts and manages
its shared settings. OpenCode downloads the plugin on its first launch after
activation; restart OpenCode to load it.

After applying Home Manager, ask an agent to follow
`~/devs/unixverse/opencode/BOOTSTRAP.md` for other external plugin/skill
dependencies.
Then run `bash ~/devs/unixverse/scripts/bootstrap-opencode.sh install`.
The script only links repo-managed guidance; it never clones or updates
third-party repositories. Run
`bash ~/devs/unixverse/scripts/bootstrap-opencode.sh check` to validate the
wiring.

The OpenCode wrapper loads an optional machine-local
`~/.config/opencode/opencode.local.json` config. An agent following the
bootstrap guide configures Pencil there; no Pencil path is stored in this repo.

- **Build only (safe)**:
  - `sudo nixos-rebuild build --flake ~/devs/unixverse#rog-laptop`
  - `sudo nixos-rebuild build --flake ~/devs/unixverse#wsl`
- **Dry-run build plan**:
  - `sudo nixos-rebuild dry-build --flake ~/devs/unixverse#rog-laptop`
  - `sudo nixos-rebuild dry-build --flake ~/devs/unixverse#wsl`
- **Switch/apply**:
  - `sudo nixos-rebuild switch --flake ~/devs/unixverse#rog-laptop`
  - `sudo nixos-rebuild switch --flake ~/devs/unixverse#wsl`
- **Update flake inputs** (changes `flake.lock`): `nix flake update --flake ~/devs/unixverse`
- **Check flake evaluation**: `nix flake check --flake ~/devs/unixverse`

`nix build` and `nixos-rebuild build` may create a local `result` symlink to a
store path. It is generated output, ignored by git, and safe to remove when you
do not need the current build artifact.

## Included components

- Home Manager for user-level configuration.
- NixOS-WSL for the `wsl` host.
- nixos-hardware for machine-specific hardware modules.
- Zen Browser, Spicetify, and Catppuccin inputs for desktop/user features.

## Repo map

- `flake.nix`: single source of truth (hosts/inputs)
- `hosts/<name>/`: machine-specific NixOS configuration
- `modules/nixos/`: shared NixOS modules
- `home/dizzi21/`: Home Manager configuration

## Add a new host

1. Create `hosts/<name>/configuration.nix`
2. Add the host to `nixosConfigurations` in `flake.nix`
3. Import hardware configuration or nixos-hardware modules if the host needs them
4. Pick the appropriate shared modules from `modules/nixos/`
5. Add the Home Manager user module in `flake.nix` if the host should manage user config
6. Keep hardware quirks in `hosts/<name>/` (not in shared modules)
7. Validate the host build:

   `nix build .#nixosConfigurations.<name>.config.system.build.toplevel`

## Conventions

- Keep shared personal settings in `modules/nixos/personal-base.nix`; put
  machine-specific settings in `hosts/<name>/`.
- Keep `hosts/<name>/configuration.nix` for machine-specific settings only.
- Prefer small, focused changes with clear sections and ordering.
- Pencil MCP is configured locally in the Pencil application, not in this repo.
- WSL requires `users.users.dizzi21.linger = true`; do not remove it without
  verifying `nixos-rebuild switch` can reach the user D-Bus.
