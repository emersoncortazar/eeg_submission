# Ten questions a judge is likely to ask

Short, honest answers. Every claim here points to something in the repo or something you can watch happen on the site.

**1. What is real here?**
Everything on screen. The machines are GPU servers we rent by the hour; each one joined and reports itself, the jobs actually run on them, and the database started empty, so every partner and deal was typed in by a person (`docs/honest.md` lists where each number comes from).

**2. Why rented GPUs, and not Lightning's?**
We had no access to Lightning's fleet, and a fake fleet working on fake numbers proves nothing. So we rented eight GPUs of five kinds (RTX 2000 Ada, RTX A5000, A40, L4 and L40S). Each joins, gets held, runs a model and is released exactly the way a machine in Lightning's data centers would, and an operator's real fleet loads through the same routes from a spreadsheet. The models they run here are small (about 1 billion parameters).

**3. What problem does this solve for Lightning?**
Lightning sells through its own sellers and through partners, and the two can't see what each other has promised, so the same GPU can be sold twice or a customer gets the wrong GPU. Vitals shows what is really free, matches a customer to the GPU they need, and holds it the moment a deal is registered.

**4. What stops two partners selling the same GPU?**
Checking what's free and holding it happen in one locked database step. We tested 100 registrations at the same moment and 8 people renting the last machine at once: every machine held no more than it has, and exactly one person got the last one.

**5. Why not just a spreadsheet of free GPUs?**
A spreadsheet adds GPUs up. Eight free GPUs spread over four machines can't run a job that needs eight together, so we count by "shape", machine by machine, and show the scattered leftovers separately.

**6. How does it pick the GPU for a customer?**
Tin's matcher works out the memory the model and its users need, then picks among the free machines in that partner's allocation that are fast enough in their own measured tests. For Lightning's published price list it solves for the cheapest mix and says what each option rests on.

**7. Where do the prices and specs come from?**
Azure's official public price feed and Wikipedia's data center GPU table, read through String, each saved with its link and the time it was read. If a read fails, the last good number stays with its old date, and we never read sites whose terms forbid it.

**8. Is it safe to let machines you don't control join?**
A machine never runs anything the server sends. A job can only load, question or unload a model from a fixed list, or run the built-in training task for a set number of seconds, so there's no way to send it code or a command.

**9. Does it scale to a real fleet?**
A 36,000-GPU spreadsheet loads in under a tenth of a second, a deal registers in under a tenth, and the heaviest screens (capacity, plan) answer in 1 to 1.5 seconds at that size. We have not loaded Lightning's real fleet and don't claim to.

**10. What isn't finished?**
The server is on a free hosting plan whose database is wiped by every deploy, so partners, deals and rates have to be entered again after one. Partner links and the desk passcode are prototype-level security, and the GPU specs still need a person to check them against NVIDIA's data sheets.

Sources and methods: `docs/pitch-capacity.md` (Microsoft's Kerveros, 2023, for counting what still fits; Meta's RAS, 2021, for keeping about 2% aside for failures).
