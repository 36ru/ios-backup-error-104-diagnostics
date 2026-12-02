# iOS Backup Error 104 Diagnostics

[![CI](https://github.com/36ru/ios-backup-error-104-diagnostics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/36ru/ios-backup-error-104-diagnostics/actions/workflows/ci.yml)

English | [Русский](README.ru.md)

Identify potentially unreadable files when an iPhone backup fails with `MBErrorDomain/104` — without jailbreaking the device.

## The problem

```
ErrorCode 104: Multiple errors uploading files (MBErrorDomain/104)
```

A backup may fail near completion without revealing which files caused the failure. This project adds diagnostic logging to `idevicebackup2` from libimobiledevice and provides a Python script that summarizes the resulting log.

It is a diagnostic tool, not an automatic repair or data recovery utility. Error 104 can have causes other than unreadable files.

## Requirements

- Ubuntu 24.04 LTS (tested with the Ubuntu source package `libimobiledevice=1.3.0-8.1build3`). Other distributions and source versions are not validated.
- Python 3.10 or later (CI targets 3.10–3.14).
- USB connection, an unlocked iPhone, and a trusted computer.
- Sufficient free disk space for a full backup and diagnostic logs.

## 1. Install build dependencies

```bash
sudo apt update
sudo apt install git build-essential autoconf automake libtool pkg-config patch binutils dpkg-dev python3 libimobiledevice-utils ifuse
```

Enable source repositories (`deb-src`) in your Ubuntu APT configuration. On a standard Ubuntu 24.04 installation, inspect `/etc/apt/sources.list.d/ubuntu.sources` and change the relevant `Types: deb` lines to `Types: deb deb-src`, preserving the other settings. Then run:

```bash
sudo apt update
sudo apt build-dep libimobiledevice
```

The build script requires the exact source package listed above. If APT no longer provides that version, stop rather than applying the patch to an arbitrary version.

## 2. Build the diagnostic client

```bash
git clone https://github.com/36ru/ios-backup-error-104-diagnostics.git
cd ios-backup-error-104-diagnostics
./scripts/build.sh
```

Expected final output includes `=== Build successful ===` and `idevicebackup2 1.3.0`. The script downloads the source package, applies the patch, builds the client and checks for diagnostic markers. It does not install or replace system libraries.

Use the executable at `build/libimobiledevice-1.3.0/tools/idevicebackup2`, not the system executable or the raw binary in `.libs/`.

## 3. Capture a diagnostic backup

Connect your iPhone, unlock it and accept the trust prompt if necessary. Check that the device is detected:

```bash
idevice_id -l
```

Disconnect other iPhones before proceeding. Keep existing backups untouched. Create a separate private working directory:

```bash
umask 077
RUN_DIR=$(mktemp -d "$HOME/ios-backup-diagnostics.XXXXXXXX")
mkdir "$RUN_DIR/backup"
```

From the repository root, run:

```bash
./build/libimobiledevice-1.3.0/tools/idevicebackup2 \
  backup --full "$RUN_DIR/backup" \
  > "$RUN_DIR/backup-output.log" \
  2> "$RUN_DIR/files.log"
backup_status=$?
printf 'Backup command exit status: %s\n' "$backup_status"
```

To monitor progress from a second terminal, use `tail -f` on `backup-output.log` in the newly created directory.

The patch does not change backup encryption settings. If encryption is already enabled, preserve the password securely. Do not disable encryption simply to diagnose a failure.

## 4. Analyze the log

```bash
python3 scripts/analyze-backup.py "$RUN_DIR/files.log"
```

Optional private JSON report (the output file must not already exist):

```bash
python3 scripts/analyze-backup.py "$RUN_DIR/files.log" \
  --json "$RUN_DIR/report.json"
```

The analyzer reports file transfer events, completion code pairs, remote messages and unique affected source paths. `suspected_error` and `review_required` are diagnostic classifications, not proof of corruption.

Try the synthetic example without connecting a phone:

```bash
python3 scripts/analyze-backup.py examples/sample-backup.txt
```

Expected summary:

```
file_begin_events: 3
file_end_events: 3
remote_messages: 2
malformed_events: 0
unique_affected_paths: 2
```

## 5. Verify a suspected unreadable media file (optional)

Only proceed if the report identifies a media file you can access through the normal iOS media interface. Snapshot paths such as `/.b/6/Media/DCIM/...` are not necessarily directly accessible paths; for this example the corresponding AFC path is `DCIM/...`.

```bash
mkdir -p "$HOME/iphone-media-check"
ifuse -o ro "$HOME/iphone-media-check"
```

For example, substituting the actual relative path identified in your report:

```bash
stat -- "$HOME/iphone-media-check/DCIM/100APPLE/IMG_0002.MOV"
cat -- "$HOME/iphone-media-check/DCIM/100APPLE/IMG_0002.MOV" > /dev/null
echo $?
fusermount -u "$HOME/iphone-media-check"
```

An I/O error during a complete read supports the diagnosis. A missing file, or a file outside the accessible AFC media tree, does not prove corruption. Do not attempt to remove internal databases or caches using this tool.

If an affected photo or video can be identified in the Photos app, first try to preserve or recover it from another trusted copy. Only consider removing it through the Photos app if you accept losing that item. With iCloud Photos, deletion can propagate to other devices. Permanent deletion is irreversible. Do not empty the entire Recently Deleted album for this procedure.

Retry the backup in a new private directory after addressing the verified issue. Keep the original phone and all usable backups until the restored data has been checked.

## Real-world result

In one observed case, an iPhone 14 backup failed repeatedly through multiple migration and backup methods. The patched client revealed two unreadable media paths apparently associated with the same video: one in DCIM and another in the iCloud Photos cache. Both returned `Input/output error (5)` and failed independent read checks. After the affected video was removed through Photos, the next backup succeeded and the user completed migration to a new iPhone.

| Diagnostic metric | Failed backup | Successful retry |
| --- | ---: | ---: |
| FILE_BEGIN events | 68,304 | 68,337 |
| FILE_END events | 68,304 | 68,337 |
| REMOTE_MESSAGE events | 2 | 0 |
| Malformed events | 0 | 0 |
| Unique affected paths | 2 | 0 |

This is one verified case, not a guarantee of success for other devices.

## Limitations and privacy

- The patch adds logging; it does not repair files, bypass encryption, reconstruct manifests or grant unrestricted filesystem access.
- A remote message can be a normal transfer terminator. The analyzer uses heuristic text matching and may miss errors or report benign messages.
- The log format is line-based; unusual filenames containing newlines or delimiter strings may be parsed incorrectly.
- The analyzer exit status reflects analysis execution, not backup success. No findings does not prove a usable backup. Check the original backup result and verify the restored data.
- Logs, JSON reports and backups can contain private paths, device identifiers and personal information. Keep them local; never post raw logs or backups in public issues. The bundled example is synthetic.
- The patched build and device workflow were tested on one Ubuntu setup; CI tests scripts, not physical devices or the native build.

## Development

```bash
bash -n scripts/build.sh
python3 -m unittest discover -s tests -v
```

## License and attribution

See [LICENSE](LICENSE) and [NOTICE](NOTICE). This independent project is based on [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice) and is not affiliated with Apple or the upstream maintainers.

## Case study

Read the [real-world case study](docs/case-study.md) for a detailed account of how MBErrorDomain/104 was investigated and resolved without jailbreak.
