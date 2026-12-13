# Pitch pieces: the count, the hold and the buffer (C36, C37)

Sacha's part. Every claim below is about code in `api/capacity/` and is backed by a test in `api/tests/`.

## Where the method comes from (C36)

**The count and the hold rule follow Microsoft's.** Azure decides whether to accept a new virtual machine with a
system called Kerveros (Sajal et al., OSDI 2023). For every machine size it keeps an "allocable" count: how many more of
that size can still fit, server by server. A request is accepted only if that count covers it. Vitals counts the same
way. For each chip and each request shape (1, 2, 4 or 8 GPUs needed together on one machine) it counts what can still be
placed, machine by machine, not GPUs added up across machines (`fit()` and `site_free()` in `api/capacity/routes.py`).
Registering a deal is the admission decision. In one database transaction the count is checked, the deal is placed on
named machines, and a hold with an expiry is written, so two partners can never both get the last machine. A test sends
100 registrations at once and checks that no machine is ever over its size.

**The failure buffer follows Meta's.** Meta's region-wide allocator, RAS (Newell et al., SOSP 2021), keeps one shared
pool of about 2% of a region's servers to replace random failures, plus buffers inside each reservation for correlated
failures. Vitals keeps a buffer of a set percentage of each machine type plus a fixed extra (`BUFFER_PERCENT`,
`BUFFER_EXTRA`), and none at all on a team machine, where holding back the one GPU would leave nothing to sell. The
correlated-failure part of RAS is not built.

Sources:
- Kerveros: https://www.usenix.org/conference/osdi23/presentation/sajal and the talk slides,
  https://www.usenix.org/system/files/osdi23_slides_sajal.pdf ("For every VM type, count of additional VMs that can fit")
- RAS: https://research.facebook.com/file/4561236690664587/RAS-Continuously-Optimized-Region-Wide-Datacenter-Resource-Allocation.pdf
  (shared random-failure buffer about 2% of region capacity; about 4% more for correlated failures)

## Three questions a judge is likely to ask (C37)

**"What stops two partners from selling the same GPU?"**
Registering checks what is free and holds it in the same database step, which takes a write lock first. The second
partner is told plainly what is left, with the nearest other machine that is free. We test it with 100 registrations
arriving at once: no machine ever holds more than it has.

**"How is this different from a spreadsheet of free GPUs?"**
A spreadsheet adds GPUs up. Eight free GPUs spread over four machines cannot run a job that needs eight on one machine.
Vitals counts by shape, machine by machine, and shows the leftovers that no usual request can use as "fragmented". It
also holds what a partner registers, so the count is right for the next person, and it shows the desk when two parties
chase the same customer.

**"Does it work on a real fleet, or only on machines?"**
The same routes take an operator's spreadsheet of sites, machines, commitments and arrivals (`POST /import`), and live
updates afterwards (`POST /events`). We timed a 36,000-GPU sheet: loading took 0.06 s, what a partner can offer 0.1 s,
registering a deal 0.06 s. We have not loaded Lightning's real fleet and do not claim we have. This weekend the machines
are machines in the room, and approving a deal runs a real model on one.
