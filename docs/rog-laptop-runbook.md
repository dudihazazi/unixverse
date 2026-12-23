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
2. **Expose T3 on the tailnet.** On ROG, run:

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

## Live webcam

`rog-webcam` runs as `dizzi21`, with the `video` and `audio` groups added
only to the service. It listens on `127.0.0.1:8765`. At boot the page is
available locally, but neither device is opened. Start is video-only;
**Enable mic** adds live audio. **Stop** or a 10-minute session limit
releases the devices. The service does not save video or audio.

Test the page at `http://127.0.0.1:8765` on ROG (or via an SSH tunnel)
before publishing it. Check that video works, that enabling the mic
captures the built-in input, and that stopping and starting again works.

For phone access, first enable MagicDNS and HTTPS certificates for the
tailnet if necessary. Restrict access to ROG TCP `8443` to the clients
allowed to view **and control** the camera. The page has no separate
login; a broad tailnet grant also gives those users camera access.
Verify `8443` is unused in `tailscale serve status`, then on ROG run:

```sh
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8765
tailscale serve status
```

Bookmark the HTTPS URL shown for port `8443` and test it from the phone
over cellular with Tailscale connected. Do not enable Funnel or router
port forwarding. Remove only the webcam endpoint with
`sudo tailscale serve --https=8443 off`; leave T3 on port `3773`.
