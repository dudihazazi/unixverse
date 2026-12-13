# rog-laptop recovery runbook

This runbook can be synced with the repository. Keep live credentials,
pairing links, and deployment-specific addresses out of it.

`rog-laptop` boots to a text console. OpenSSH, Tailscale, T3 Code, and the
personal OpenCode service start without a COSMIC login. T3 and OpenCode run
as `dizzi21`, so a paired T3 client can direct an agent with that user's file
access. Only pair devices you trust. For local desktop use, run `gui-on` to
show the COSMIC login screen. Log out of COSMIC before running `gui-off`.

A rebuild installs the services but does not enroll devices, recreate
Tailscale access rules, pair T3 clients, or sign in to providers.

1. **Establish recovery SSH first.** Work from the local console on the first
   boot. Make sure the recovery client has the private key matching the
   authorized **public** key in the host configuration, or update the public
   key before applying it. Run `sudo tailscale up` on ROG and enroll the client
   in the same tailnet. Use Tailscale device approval and restrict access to
   ROG: allow TCP `22` from recovery clients and TCP `3773` from T3 clients.
   Tailnet grants are additive, so an allow-all rule defeats these restrictions.
   This uses OpenSSH, not the Tailscale SSH feature. Verify a new SSH connection
   from outside the local network before proceeding, and check the server's
   SSH host-key fingerprint against the local console.
2. **Expose only T3 on the tailnet.** On ROG, run:

   ```sh
   sudo tailscale serve --bg --tcp=3773 tcp://127.0.0.1:3773
   tailscale serve status
   ```

   This persists across reboots. T3 itself listens on `127.0.0.1:3773`;
   OpenCode listens on `127.0.0.1:49374` and is not forwarded. Do not enable
   Funnel or router port forwarding. The Android app uses HTTP inside the
   encrypted tailnet, so this setup does not require Tailscale HTTPS certificates.
3. **Configure the OpenCode provider locally.** As `dizzi21`, sign in to the
   desired model provider with `opencode auth login`. Open the T3 admin UI at
   `http://127.0.0.1:3773` on ROG, or run the following from a recovery client
   and open the same address in that client's browser:

   ```sh
   ROG_TAILNET_ADDRESS='replace-with-the-rog-tailnet-address'
   ssh -N -L 127.0.0.1:3773:127.0.0.1:3773 "dizzi21@$ROG_TAILNET_ADDRESS"
   ```

   If the browser is not yet paired, issue a separate token on ROG and open its
   pairing URL in that browser:

   ```sh
   t3 pair --base-dir /var/lib/t3-code \
     --scope orchestration:read --scope settings:write --scope providers:manage
   ```

   In **Settings → Providers**, enable OpenCode. Set the binary path to
   `/etc/profiles/per-user/dizzi21/bin/opencode` and the server URL to
   `http://127.0.0.1:49374`. Get the server password locally with
   `opencode service get password` and enter it only in T3. Refresh provider
   status and check that models appear. For optional GitHub PR integration,
   run `gh auth login` on ROG and rescan in T3 source control settings.
4. **Pair and test the phone.** On ROG, issue a fresh, scoped token:

   ```sh
   t3 pair --base-dir /var/lib/t3-code --label android \
     --scope orchestration:read --scope orchestration:operate --scope filesystem:read
   ```

   In the Android app, enter `http://<rog-tailnet-ip>:3773` and the pairing
   code manually; the generated `127.0.0.1` URL is for local pairing. Reboot
   with the laptop on AC, close the lid, and verify a new SSH connection and a
   T3 turn over mobile data without logging in locally. On ROG, all four
   services should report `active`:

   ```sh
   systemctl is-active tailscaled sshd t3-code opencode-personal
   ```

Keep recovery private keys, pairing links, OpenCode and GitHub credentials,
and machine-specific secrets out of Git. Back up `/var/lib/t3-code` and the
personal OpenCode configuration, state, and data under `~/.config/opencode`,
`~/.local/state/opencode`, and `~/.local/share/opencode` only in encrypted
storage if you need to preserve threads or credentials. Otherwise, re-enroll,
sign in, and pair again after a fresh install.
