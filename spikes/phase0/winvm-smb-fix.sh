#!/usr/bin/env bash
# Turn off SMB oplocks and leases in the Samba of the Windows container narrative-winvm, then make Windows reconnect.
# Windows caches the listing of Z: under a lease, and Samba doesn't break the lease when a file changes on the host
# disk, so Windows doesn't see a new run.bat. The container writes /etc/samba/smb.conf at each start, so run this
# script after each start of the container.
set -euo pipefail
docker exec narrative-winvm sh -c '
  grep -q "smb2 leases = no" /etc/samba/smb.conf ||
    sed -i "/^\[global\]/a\    oplocks = no\n    level2 oplocks = no\n    smb2 leases = no" /etc/samba/smb.conf
  smbcontrol all reload-config
  smbcontrol smbd close-share Data
  testparm -s 2>/dev/null | grep -E "oplocks|leases"
'
