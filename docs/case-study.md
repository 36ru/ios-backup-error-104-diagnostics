# Case study: diagnosing MBErrorDomain/104 without jailbreak

[Back to README](../README.md)

## Summary

An iPhone 14 with approximately 127 GB of used storage repeatedly failed to complete a backup or migrate its data to an iPhone 17 Pro Max. A small diagnostic patch to `idevicebackup2` exposed two unreadable file paths. After confirming the read failures and removing the affected video using the native Photos application, an encrypted backup completed successfully and the migration succeeded.

This is a report of one real-world incident, not proof that every MBErrorDomain/104 error has the same cause. Paths and file identifiers shown below are synthetic; numerical results are from the experiment.

## Environment

| Component | Environment |
| --- | --- |
| Source device | iPhone 14 |
| Destination device | iPhone 17 Pro Max |
| Linux host | Ubuntu 24.04 LTS |
| Backup client | libimobiledevice 1.3.0, Ubuntu source package 1.3.0-8.1build3 |
| Alternative client | Apple Devices on Windows 11 in a virtual machine |
| Backup encryption | Enabled |
| Jailbreak | Not used |

## 1. Reproducing the failure

Wireless and wired device-to-device migration and an iCloud restore failed near completion. Apple Devices on Windows also failed to create a backup, reporting a read/write error. Native Linux backups repeatedly failed near 99% with the following message:

```text
ErrorCode 104: Multiple errors uploading files (MBErrorDomain/104)
```

The repeated failures across different clients suggested that investigating the source device and its data was worthwhile. They did not, by themselves, establish the root cause of every failed migration attempt.

An incomplete encrypted backup lacked the final manifest files. Rather than attempting to reconstruct the backup database, the investigation focused on obtaining a complete backup from the source device.

## 2. Inspecting device logs

The `idevicesyslog` utility exposed errors from BackupAgent2, including MBErrorDomain/100 followed by MBErrorDomain/104. The available system logs did not clearly identify the affected media paths. Other messages, including SQLite-related errors, were present but were not established as the cause of the backup failure.

## 3. Instrumenting the backup client

The receive-files handler in `tools/idevicebackup2.c` was instrumented with three diagnostic events written to standard error:

| Event | Information |
| --- | --- |
| `FILE_BEGIN` | Source and destination paths |
| `FILE_END` | Paths and transfer completion codes |
| `REMOTE_MESSAGE` | Paths, previous transfer code and message from the device |

Each event was flushed immediately. The patch added logging rather than intentionally changing the transfer protocol or attempting to skip unreadable files.

The modified client was built locally without replacing the system installation. See the [README](../README.md) for reproduction instructions and the [patch](../patches/idevicebackup2-1.3.0-diagnostics.patch) for implementation details.

## 4. Finding the unreadable paths

The instrumented backup processed 68,304 file-begin events and received two remote error messages. Both reported `Input/output error (5)`.

The following synthetic excerpt illustrates the observed pattern:

```text
[REMOTE_MESSAGE] source=/.b/6/Media/DCIM/100APPLE/IMG_0002.MOV destination=/backup/bb/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb last_code=0x0c message=Input/output error (5)
[REMOTE_MESSAGE] source=/.b/6/Media/PhotoData/CPL/storage/filecache/example/video.mov destination=/backup/cc/cccccccccccccccccccccccccccccccccccccccc last_code=0x0c message=Input/output error (5)
```

One path pointed to a video in DCIM and the other to an iCloud Photos cache entry. Both had the same size (87,000,559 bytes) and modification timestamp. These observations suggested that they represented the same underlying video, although byte-for-byte equality could not be established because neither file could be read completely.

Remote messages are not always errors: the protocol also uses remote-message codes as transfer terminators. The analyzer therefore treats explicit error text as a suspected error and uses heuristic classification rather than assuming that every remote message is a failure.

## 5. Confirming the read failure independently

The media filesystem was mounted through `ifuse` in read-only mode. Both media paths were accessible to `stat`, but attempts to read their contents with `cat` redirected to `/dev/null` failed with an input/output error and a nonzero exit status.

This established that successful metadata access did not imply successful content access. It also provided independent evidence of a read failure outside the backup client.

The snapshot prefix in a diagnostic source path is not a literal path inside the AFC media mount. Not every backup path is accessible through `ifuse`.

## 6. Resolving this specific incident

The affected video was identified on the source iPhone and removed using the native Photos application. Both previously unreadable media paths subsequently became unavailable through the mount. No jailbreak, direct cache deletion, manifest reconstruction or automatic repair was used.

**Important:** deleting a photo or video can propagate to other devices through iCloud Photos. Preserve a readable copy if possible, verify the affected item, and understand the consequences before deleting anything. Never bulk-delete files based solely on diagnostic output. This tool does not delete or repair files.

## 7. Validating the outcome

A subsequent encrypted backup completed successfully. The client received the final `Status.plist`, `Manifest.plist` and `Manifest.db` files, reported `Backup Successful`, and the status plist contained `SnapshotState: finished`.

The analyzer produced the following results on the original failed run and the successful retry:

| Metric | Failed run | Successful retry |
| --- | ---: | ---: |
| File-begin events | 68,304 | 68,337 |
| File-end events | 68,304 | 68,337 |
| Remote messages | 2 | 0 |
| Malformed events | 0 | 0 |
| Unique affected source paths | 2 | 0 |
| Backup result | Failed | Successful |

A file-end event is a diagnostic observation, not proof that a particular file was transferred successfully. Likewise, zero findings in an analyzer report alone cannot prove backup success.

The subsequent migration to the new iPhone was reported successful. This report does not establish which physical storage or software fault originally made the video unreadable.

## 8. Lessons and limitations

- A single problematic media item can prevent a complete backup in at least some circumstances.
- Logging original paths and remote messages can make otherwise generic backup errors actionable.
- Independent read-only verification helps distinguish a suspected error from a reproducible read failure.
- The patch was tested against the specified Ubuntu source package; compatibility with other versions is not established.
- The log format is text-based and error classification is heuristic. Unusual paths or messages may not parse or classify correctly.
- The tool cannot repair unreadable data, guarantee backup success, or diagnose every cause of MBErrorDomain/104.
- Raw logs, JSON reports and backup contents may contain private information. Do not publish them without careful review.

The public repository includes only synthetic sample events, not original device logs or backup files.
