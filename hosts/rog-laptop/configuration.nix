{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:

let
  t3 = inputs.llm-agents.packages.${pkgs.stdenv.hostPlatform.system}.t3code.unwrapped;
  personalUser = "dizzi21";
  personalHome = config.users.users.${personalUser}.home;
  personalProfile = "/etc/profiles/per-user/${personalUser}";
  personalOpenCode = "${personalProfile}/bin/opencode";
  startOpenCodeIfIdle = pkgs.writeShellScript "start-personal-opencode-if-idle" ''
    status="$(${personalOpenCode} service status)" || exit 255
    case "$status" in
      http://*|https://*) exit 1 ;; # Leave an already running personal service alone.
    esac
  '';
  t3State = "t3-code";
  graphicalOnly = {
    wantedBy = lib.mkForce [ "graphical.target" ];
    partOf = [ "graphical.target" ];
  };
in
{
  imports = [
    ./hardware-configuration.nix
    ./webcam
    inputs.nixos-hardware.nixosModules.asus-rog-gl552vw
    ../../modules/nixos/personal-base.nix
    ../../modules/nixos/desktop.nix
  ];

  # Bootloader
  boot.loader.systemd-boot.enable = true;
  boot.loader.efi.canTouchEfiVariables = true;

  # Boot as a server; start the graphical target only when using COSMIC.
  systemd.defaultUnit = lib.mkForce "multi-user.target";
  systemd.services = {
    cosmic-greeter-daemon = graphicalOnly;
    avahi-daemon = graphicalOnly;
    cups-browsed = graphicalOnly;
    cups.partOf = [ "graphical.target" ];
    switcheroo-control = graphicalOnly;
  };
  systemd.sockets = {
    avahi-daemon = graphicalOnly;
    cups = graphicalOnly;
  };

  # Host identity
  networking.hostName = "rog-laptop";
  networking.networkmanager.enable = true;
  networking.networkmanager.dns = "none";
  users.users.dizzi21.extraGroups = [ "networkmanager" ];
  networking.nameservers = [
    "9.9.9.9"
    "149.112.112.112"
    "2620:fe::fe"
    "2620:fe::9"
    "1.1.1.1"
    "1.0.0.1"
    "2606:4700:4700::1111"
    "2606:4700:4700::1001"
  ];

  # Recovery SSH over the tailnet; do not open the port on LAN interfaces.
  services.tailscale.enable = true;
  services.openssh = {
    enable = true;
    openFirewall = false;
    settings = {
      AllowUsers = [ "dizzi21" ];
      KbdInteractiveAuthentication = false;
      PasswordAuthentication = false;
      PermitRootLogin = "no";
    };
  };
  networking.firewall.interfaces.tailscale0.allowedTCPPorts = [ 22 ];
  users.users.dizzi21.openssh.authorizedKeys.keys = [
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOLwWKLn8xgNSv0p1Q5Q8UbVoeke+z241zuElX2XVutJ rog-recovery"
  ];

  # Keep the server reachable with the lid closed on external power.
  services.logind.settings.Login.HandleLidSwitchExternalPower = "ignore";

  # Register the same shared service used by the personal OpenCode TUI.
  systemd.services.opencode-personal = {
    description = "Personal OpenCode shared service";
    wantedBy = [ "multi-user.target" ];
    after = [ "network.target" ];
    unitConfig.RequiresMountsFor = personalHome;
    path = [
      personalProfile
      pkgs.bashInteractive
      pkgs.git
      pkgs.openssh
    ];
    environment.HOME = personalHome;
    serviceConfig = {
      Type = "exec";
      User = personalUser;
      WorkingDirectory = personalHome;
      ExecCondition = startOpenCodeIfIdle;
      ExecStart = "${personalOpenCode} serve --service --hostname 127.0.0.1 --port 49374";
      StandardOutput = "null";
      StandardError = "journal";
      UMask = "0077";
      NoNewPrivileges = true;
      Restart = "on-failure";
      RestartSec = "5s";
    };
  };

  # Use the personal account so T3 and its external OpenCode see the same project paths.
  users.users.dizzi21.packages = [ t3 ];
  systemd.services.t3-code = {
    description = "T3 Code headless server";
    wantedBy = [ "multi-user.target" ];
    wants = [ "opencode-personal.service" ];
    after = [
      "network.target"
      "opencode-personal.service"
    ];
    unitConfig.RequiresMountsFor = personalHome;
    path = [
      personalProfile
      pkgs.bashInteractive
      pkgs.git
      pkgs.openssh
    ];
    environment = {
      HOME = personalHome;
      T3CODE_HOME = "/var/lib/${t3State}";
      T3CODE_TELEMETRY_ENABLED = "false";
      T3CODE_PORT_DISCOVERY = "0";
    };
    serviceConfig = {
      ExecStart = "${t3}/bin/t3 serve --host 127.0.0.1 --port 3773";
      # Foreground `serve` prints a startup pairing secret to stdout.
      StandardOutput = "null";
      StandardError = "journal";
      User = personalUser;
      StateDirectory = t3State;
      StateDirectoryMode = "0700";
      WorkingDirectory = personalHome;
      UMask = "0077";
      NoNewPrivileges = true;
      ProtectSystem = "full";
      Restart = "on-failure";
      RestartSec = "5s";
    };
  };

  programs.localsend = {
    enable = true;
    openFirewall = true;
  };

  # NVIDIA PRIME offload (Intel as primary)
  services.xserver.videoDrivers = [ "nvidia" ];
  hardware.nvidia = {
    package = config.boot.kernelPackages.nvidiaPackages.legacy_580;
    modesetting.enable = true;
    powerManagement.enable = true;
    prime.offload.enable = true;
    prime.offload.enableOffloadCmd = true;
  };

  # System version
  system.stateVersion = "26.05";
}
