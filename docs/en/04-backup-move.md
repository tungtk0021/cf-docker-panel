# Backup and move

## Back up

```bash
sudo ./cfp backup
```

Or press **Back up now**. Services pause while `config/` and `data/` are archived into `backups/`; the newest 5 are kept.

- A backup contains tokens and data: treat it like a password and keep it out of Git.
- It sits on the same disk; copy it elsewhere.
- There is no schedule yet.

## Restore on the same server

```bash
sudo docker ps -q --filter "name=^cfp-" | xargs -r sudo docker stop
```

```bash
sudo mkdir old && sudo mv config data old/
```

```bash
sudo tar -xzpf backups/backup-DATE-TIME.tar.gz -C .
```

```bash
sudo ./install.sh
```

Delete `old/` once everything checks out.

## Move to another server

1. Old server: `sudo ./cfp backup` and copy the file.
2. Old server: stop everything. **Two servers must not run the same tunnel.**

```bash
sudo docker ps -q --filter "name=^cfp-" | xargs -r sudo docker stop
```

3. New server: get the source code and enter the folder.
4. Extract, keeping permissions:

```bash
sudo tar -xzpf /path/backup-DATE-TIME.tar.gz -C .
```

5. `sudo ./install.sh`

The folder path may differ. `.env` (panel address and port) is not in the backup and is recreated.
