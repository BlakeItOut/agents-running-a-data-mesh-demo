# CYCLES — agent cycle protocol

How agents take work from this repo's steering core.

## One cycle

1. Pull the top **unblocked** item from [BACKLOG.md](BACKLOG.md).
2. Work in the **smallest verifiable unit**.
3. Open **one PR per unit**.
4. In the PR description, record the [VERIFY.md](VERIFY.md) gate checks run and their results.
5. After merge: update [BACKLOG.md](BACKLOG.md) and append one line to [CYCLELOG.md](CYCLELOG.md) (`date`, `unit`, `PR`, `gate result`).

## Hard stops

- Never apply Terraform.
- Never spend money.
- Never merge your own PR.

## References

- Mission and principles: [STEERING.md](STEERING.md)
- Ordered work: [BACKLOG.md](BACKLOG.md)
- Gate: [VERIFY.md](VERIFY.md)
