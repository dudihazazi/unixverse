{ pkgs, ... }:

{
  systemd.services.rog-webcam = {
    description = "ROG live webcam";
    wantedBy = [ "multi-user.target" ];

    serviceConfig = {
      User = "dizzi21";
      SupplementaryGroups = [
        "video"
        "audio"
      ];
      ExecStart = toString [
        "${pkgs.python3}/bin/python3"
        "${./server.py}"
        "--listen 127.0.0.1 --port 8765"
        "--ffmpeg ${pkgs.ffmpeg-headless}/bin/ffmpeg"
        "--video-device /dev/v4l/by-id/usb-Chicony_Electronics_Co._Ltd._USB2.0_HD_UVC_WebCam_0x0001-video-index0"
        "--audio-device plughw:CARD=PCH,DEV=0"
        "--page ${./index.html}"
      ];
      NoNewPrivileges = true;
      ProtectHome = true;
      ProtectSystem = "strict";
      PrivateTmp = true;
      UMask = "0077";
      Restart = "on-failure";
      RestartSec = "5s";
    };
  };
}
