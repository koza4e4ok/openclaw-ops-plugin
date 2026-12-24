# Moving the gateway to a new server

The move itself follows OpenClaw's own guide: https://docs.openclaw.ai/install/migrating. Read it first, because commands change between versions. This page covers what it leaves out for the setup this plugin expects. Agree on a time with the user: the bots are offline from step 2 until step 5.

## Before the move

1. Run `health.sh` and `inspect.py summary` on the old server and keep the output to compare with later. List what lives outside the state directory: the ops timers (`~/.config/systemd/user/` of the gateway user), root timers, and any tools the agents call. OpenClaw's backup covers the config, state directory, credentials, agent directories and workspaces, not these. It also skips some folders in the state directory, such as `tools/`.
2. Stop the gateway on the old server, and the timers that start `openclaw` or write to the state directory. SQLite files copied from a running gateway can end up mismatched.

## The move

3. Create, transfer and restore the backup as the OpenClaw guide describes. The archive contains saved sign-ins and channel credentials: move it encrypted, never list or print its secret files, and ask the user before deleting any copy.
4. On the new server, the gateway user must own the state directory and workspaces, and needs lingering so its services run without a login: `loginctl show-user <user> -p Linger` should print `Linger=yes`; if not, `sudo loginctl enable-linger <user>`.
5. Start the gateway on the new server only while the old one is stopped, and keep the old one stopped and disabled. Two gateways with the same bot token fight over Telegram updates (`getUpdates` 409 conflicts), and two copies of an OAuth sign-in can invalidate each other.

## Connecting from your machine

The `Host` alias can stay the same; the user updates its `HostName` in `~/.ssh/config`. If the new server took over the old address or name, SSH stops with `REMOTE HOST IDENTIFICATION HAS CHANGED`. A new server has a new host key, so the warning is expected after a move, but it looks the same when someone intercepts the connection. Never bypass it with `StrictHostKeyChecking=no`.

1. Ask the user whether they moved or reinstalled the server. If not, stop.
2. Have the user read the fingerprint on the server itself, through the provider's web console, not over the SSH connection in question:

   ```bash
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

3. Compare it with the `SHA256:...` fingerprint in the SSH warning. For a different key type in the warning, read that file instead (`ssh_host_ecdsa_key.pub`, `ssh_host_rsa_key.pub`). Continue only if they are identical.
4. With the user's yes, remove the old key. `<name>` is the host the warning names, written `[host]:port` when the port is not 22. The previous file is kept as `known_hosts.old`.

   ```bash
   ssh-keygen -R <name>
   ```

5. The user connects once by hand (`ssh <alias>`), checks that the prompt shows the same fingerprint, and accepts. `oc-remote.sh` never prompts, so it keeps failing with `Host key verification failed` until this is done.

## After the move

1. `preflight.sh` must end with `preflight: OK`. If the user name, state directory or unit name changed, update `~/.config/openclaw-ops/config.env`.
2. Compare `inspect.py summary` and `health.sh` with the old output: the same agents, bots, workspaces and timers, and no failed units. Timers have to be enabled again on the new server.
3. Names of secret-store entries: check them with `secret-exists.sh <NAME>`. If one is missing, the user enters it again.
4. Check the memory settings, which are carried over from the old server: see "Memory settings after a resize or a move" in `troubleshooting.md`.
5. Once the load average has dropped, have the user message one bot in its topic and one in a direct message.
6. Run the backup job once and check that it succeeded. Keep the old server, stopped, until the user has seen the new one work for a few days; only they decide when to delete it.
