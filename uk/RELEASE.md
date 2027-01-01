# UK FPS lab 1.4.1 · release candidate

Local preparation only. No package publication or tag is needed. Start with [the reviewer guide](REVIEWER_GUIDE.md). The archive includes the read-only comparison modules, license, notices, issue questions, examples, reports, browser demo, docs and tests. It excludes the application, CI workflows, local logs and private review files.

From uk/ run

```sh
python3 -B package.py
(cd target && shasum -a 256 -c uk-fps-1.4.1.zip.sha256)
```

Extract into a new directory. From its uk-fps-1.4.1 root run `shasum -a 256 -c SHA256SUMS`. The sorted archive uses stored entries, fixed timestamps and modes. Every included payload file appears in the internal manifest. Rebuilding unmodified input produces identical bytes. Checksums verify reproducibility, not publisher identity.

Review scope includes 23 fixed scenarios and 12 seeded families. Multi-leg amount fits remain unverified until supported by posting references. See [the comparison](STUDY.md) and [migration notes](CHANGELOG.md). No claim of scheme approval, provider testing or regulatory compliance is made. Roll back by discontinuing this standalone directory.
