# Branch inventory and recovery (2026-12-19, Beijing time)

The [TSV](branch-tips-20261219.tsv) captures all 46 remote branch names and their exact Git object IDs **before** cleanup. It is a recoverable allowlist, not a record claiming those refs have already been deleted. At review, GitHub listed zero forks and zero open pull requests; none of these names were protected. Nothing here rewrites commit history.

- Tree of record: `main @ 4fbed9905be861e6cf5057818f6b59bb17b9e486`.
- Each of the 30 `retire` tips was separately proven a strict ancestor of this main commit. Current entry points, recent review/diagnostics tips, the named main2.0 baseline, and all six branches having commits outside main were excluded.
- Fresh branches created after the snapshot are never candidates. Never use wildcard deletions. Do not remove a name if its SHA, protection, PR status, or role has changed.
- To restore an archived tip in a clone with the full history, fetch main, look up the SHA in the TSV and verify `git merge-base --is-ancestor <sha> origin/main`. Then `git push --force-with-lease=refs/heads/<name>: origin <sha>:refs/heads/<name>`. The empty expected value requires that the remote name does not already exist. The SHA is also a permanent GitHub commit link under `https://github.com/handlast/vector-world/commit/<sha>` while retained by main.
